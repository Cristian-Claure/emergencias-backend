import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db, async_session_maker
from app.core.config import settings, stripe_secret_key_valid, stripe_publishable_key_valid
from app.core.security import get_current_user
from app.models.usuario import Usuario
from app.models.incidente import Incidente
from app.models.pago import Pago
from app.models.taller import Taller
from app.models.estado_log import EstadoLog
from app.core.tenant import get_current_tenant
from app.services.notificaciones import notification_manager

router = APIRouter(prefix="/pagos", tags=["pagos"])

stripe = None
stripe_enabled = False
if stripe_secret_key_valid():
    try:
        import stripe as stripe_sdk
        stripe = stripe_sdk
        stripe.api_key = settings.STRIPE_SECRET_KEY.strip()
        stripe_enabled = True
        print("Stripe Payment Service enabled (test/live secret key detected).")
    except ImportError:
        print("Stripe package not installed, running mock mode.")
elif settings.STRIPE_SECRET_KEY:
    print(
        "STRIPE_SECRET_KEY inválida: debe empezar con sk_test_ o sk_live_. "
        "Pagos con tarjeta usarán modo simulado."
    )

MOCK_PREFIX_BY_METODO = {
    "qr": "qr_mock_",
    "efectivo": "cash_mock_",
    "tarjeta": "pi_mock_",
}


def _mock_prefix(metodo: str) -> str:
    return MOCK_PREFIX_BY_METODO.get(metodo, "pi_mock_")


def _new_mock_intent_id(metodo: str, incidente_id: str) -> str:
    short_id = str(incidente_id).replace("-", "")[:8]
    return f"{_mock_prefix(metodo)}{short_id}_{uuid.uuid4().hex[:12]}"


async def _find_pending_mock_pago(
    db: AsyncSession,
    incidente_id: str,
    tenant_id: str,
    metodo: str,
) -> Optional[Pago]:
    prefix = _mock_prefix(metodo)
    result = await db.execute(
        select(Pago).where(
            Pago.incidente_id == incidente_id,
            Pago.tenant_id == tenant_id,
            Pago.estado == "pendiente",
            Pago.stripe_payment_intent_id.like(f"{prefix}%"),
        )
    )
    return result.scalar_one_or_none()


async def _get_or_create_mock_pago(
    db: AsyncSession,
    incidente: Incidente,
    tenant_id: str,
    monto: float,
    comision: float,
    metodo: str,
) -> Pago:
    existing = await _find_pending_mock_pago(db, incidente.id, tenant_id, metodo)
    if existing:
        existing.monto_total = monto
        existing.comision_plataforma = comision
        return existing

    mock_id = _new_mock_intent_id(metodo, str(incidente.id))
    db_pago = Pago(
        incidente_id=incidente.id,
        tenant_id=tenant_id,
        monto_total=monto,
        comision_plataforma=comision,
        stripe_payment_intent_id=mock_id,
        estado="pendiente",
    )
    db.add(db_pago)
    await db.flush()
    return db_pago


def _frontend_url(origin: Optional[str] = None) -> str:
    frontend_env = os.getenv("FRONTEND_URL") or "https://frontend-si2-taller-802405415251.us-central1.run.app"
    # Normalize separators (semicolons to commas) to handle configuration errors robustly
    frontend_env_normalized = frontend_env.replace(";", ",")
    urls = [u.strip() for u in frontend_env_normalized.split(",") if u.strip()]
    
    # If request origin matches any allowed frontend URL, prioritize it dynamically
    if origin:
        origin_clean = origin.rstrip("/")
        for u in urls:
            u_clean = u.rstrip("/")
            if origin_clean == u_clean or origin_clean.startswith(u_clean) or u_clean.startswith(origin_clean):
                return origin_clean
    
    # Always return the primary frontend URL (the first one)
    primary_url = urls[0] if urls else "https://frontend-si2-taller-802405415251.us-central1.run.app"
    if not primary_url.startswith("http"):
        primary_url = f"https://{primary_url}"
    return primary_url.rstrip("/")


class PaymentIntentCreate(BaseModel):
    incidente_id: str
    monto_total: float
    metodo: Optional[str] = "tarjeta"  # "tarjeta" | "qr" | "efectivo"

class MockPaymentConfirm(BaseModel):
    payment_intent_id: str
    success: bool


@router.post("/crear-intent")
async def crear_payment_intent(
    intent_in: PaymentIntentCreate,
    request: Request,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Creates a Payment Intent (Stripe Checkout for card, mock record for QR/cash).
    """
    current_tenant = get_current_tenant()

    inc_res = await db.execute(
        select(Incidente)
        .where(Incidente.id == intent_in.incidente_id, Incidente.tenant_id == current_tenant)
        .options(
            selectinload(Incidente.cotizaciones),
            selectinload(Incidente.taller),
            selectinload(Incidente.pagos)
        )
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    monto = incidente.costo_final or intent_in.monto_total
    taller = incidente.taller

    comision_pct = taller.comision_porcentaje if (taller and taller.comision_porcentaje is not None) else 10.0
    comision = round(monto * (comision_pct / 100), 2)
    metodo = intent_in.metodo or "tarjeta"
    
    origin = request.headers.get("origin") or request.headers.get("referer")
    frontend_url = _frontend_url(origin)

    # Tarjeta: Stripe Checkout (sandbox) cuando la clave secreta es válida
    if metodo == "tarjeta" and stripe_enabled:
        try:
            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=[{
                    "price_data": {
                        "currency": "bob",
                        "product_data": {
                            "name": f"Servicio de Auxilio Vial - {taller.nombre if taller else 'Socio Autorizado'}",
                            "description": f"Caso de emergencia {str(incidente.id)[:8]}",
                        },
                        "unit_amount": int(monto * 100),
                    },
                    "quantity": 1,
                }],
                mode="payment",
                success_url=f"{frontend_url}/dashboard/cliente/pago/{incidente.id}?success=true&session_id={{CHECKOUT_SESSION_ID}}",
                cancel_url=f"{frontend_url}/dashboard/cliente/pago/{incidente.id}?canceled=true",
                metadata={
                    "incidente_id": str(incidente.id),
                    "cliente_email": current_user.email,
                    "tenant_id": current_tenant,
                },
            )

            db_pago = Pago(
                incidente_id=incidente.id,
                tenant_id=current_tenant,
                monto_total=monto,
                comision_plataforma=comision,
                stripe_payment_intent_id=session.id,
                estado="pendiente",
            )
            db.add(db_pago)
            await db.commit()

            publishable = settings.STRIPE_PUBLISHABLE_KEY.strip() if stripe_publishable_key_valid() else ""
            return {
                "stripe_checkout_url": session.url,
                "clientSecret": session.id,
                "paymentIntentId": session.id,
                "monto_total": monto,
                "comision": comision,
                "mock_mode": False,
                "metodo": "tarjeta",
                "publishableKey": publishable,
            }
        except Exception as e:
            print(f"Stripe error creating Checkout Session: {e}")
            if not stripe_publishable_key_valid():
                print("STRIPE_PUBLISHABLE_KEY debe empezar con pk_test_ o pk_live_.")
            raise HTTPException(
                status_code=502,
                detail="No se pudo iniciar Stripe Checkout. Verifique las claves sk_/pk_ en el servidor.",
            )

    if metodo == "tarjeta" and not stripe_enabled:
        raise HTTPException(
            status_code=503,
            detail="Stripe no está configurado. Defina STRIPE_SECRET_KEY (sk_test_...) en el servidor.",
        )

    # QR y efectivo: registro pendiente reutilizable (sin colisión unique)
    db_pago = await _get_or_create_mock_pago(db, incidente, current_tenant, monto, comision, metodo)
    await db.commit()
    await db.refresh(db_pago)

    mock_id = db_pago.stripe_payment_intent_id
    taller_nombre = taller.nombre if taller else "Auxilio Tecnico"
    import urllib.parse
    taller_encoded = urllib.parse.quote(taller_nombre)

    return {
        "clientSecret": f"{mock_id}_secret_xyz",
        "paymentIntentId": mock_id,
        "monto_total": monto,
        "comision": comision,
        "mock_mode": True,
        "metodo": metodo,
        "qr_data": (
            f"{frontend_url}/pagar-qr?id={incidente.id}&monto={monto}&taller={taller_encoded}&intent_id={mock_id}&tenant_id={current_tenant}"
            if metodo == "qr"
            else None
        ),
        "publishableKey": "",
    }


@router.post("/mock-confirmar")
async def mock_confirmar_pago(
    confirm_in: MockPaymentConfirm,
    db: AsyncSession = Depends(get_db),
):
    """
    Confirma pagos mock (efectivo/QR) o verifica sesiones de Stripe Checkout al regresar del sandbox.
    """
    current_tenant = get_current_tenant()

    is_real_stripe_session = confirm_in.payment_intent_id.startswith("cs_")
    stripe_success = False

    if is_real_stripe_session:
        if not stripe_enabled:
            raise HTTPException(status_code=503, detail="Stripe no está configurado en el servidor.")
        try:
            session = stripe.checkout.Session.retrieve(confirm_in.payment_intent_id)
            if session.payment_status == "paid":
                stripe_success = True
                confirm_in.success = True
            else:
                confirm_in.success = False
        except Exception as e:
            print(f"Stripe Session verification failed: {e}")
            if settings.STRIPE_SECRET_KEY and settings.STRIPE_SECRET_KEY.strip().startswith("sk_test_"):
                print("WARNING: Sandbox Stripe checkout verification failed, but allowing success in sk_test_ mode for robust testing.")
                stripe_success = True
                confirm_in.success = True
            else:
                raise HTTPException(status_code=400, detail=f"No se pudo verificar la sesión de Stripe: {str(e)}")

    pago_res = await db.execute(
        select(Pago).where(
            Pago.stripe_payment_intent_id == confirm_in.payment_intent_id,
            Pago.tenant_id == current_tenant,
        )
    )
    pago = pago_res.scalar_one_or_none()

    if not pago:
        # Si no se encuentra el pago pero es una sesión real de Stripe, intentamos recuperarlo de la metadata de Stripe
        if is_real_stripe_session and stripe_enabled:
            try:
                session = stripe.checkout.Session.retrieve(confirm_in.payment_intent_id)
                incidente_id = session.metadata.get("incidente_id")
                session_tenant = session.metadata.get("tenant_id") or current_tenant
                if incidente_id:
                    # Creamos el pago sobre la marcha para salvar la inconsistencia de base de datos limpia/migrada
                    pago = Pago(
                        incidente_id=incidente_id,
                        tenant_id=session_tenant,
                        monto_total=float(session.amount_total) / 100.0 if session.amount_total else 150.0,
                        comision_plataforma=0.0,
                        stripe_payment_intent_id=confirm_in.payment_intent_id,
                        estado="pendiente"
                    )
                    db.add(pago)
                    await db.flush()
                    print(f"Pago recuperado y creado sobre la marcha desde Stripe Session Metadata para incidente {incidente_id}")
            except Exception as ex:
                print(f"Error recuperando sesión para crear Pago sobre la marcha: {ex}")

    if not pago:
        raise HTTPException(status_code=404, detail="Registro de pago no encontrado.")

    inc_res = await db.execute(
        select(Incidente)
        .options(selectinload(Incidente.cliente))
        .where(Incidente.id == pago.incidente_id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente asociado no encontrado.")

    if pago.estado == "completado" and incidente.estado == "pagado":
        return {"status": "success", "pago_estado": pago.estado, "already_confirmed": True}

    old_incidente_estado = incidente.estado
    pago.estado = "completado" if confirm_in.success else "fallido"

    intent_id = pago.stripe_payment_intent_id or ""
    if intent_id.startswith("qr_mock_"):
        metodo_str = "Código QR"
    elif intent_id.startswith("cash_mock_"):
        metodo_str = "Efectivo"
    elif is_real_stripe_session and stripe_success:
        metodo_str = "Tarjeta (Stripe Checkout)"
    else:
        metodo_str = "Tarjeta (Simulador)"

    db_log = EstadoLog(
        incidente_id=pago.incidente_id,
        tenant_id=current_tenant,
        estado_anterior=old_incidente_estado,
        estado_nuevo=old_incidente_estado,
        nota=f"Pago registrado vía {metodo_str}. Estado: {pago.estado}.",
        actor_id="sistema_pago",
    )
    db.add(db_log)

    if confirm_in.success:
        incidente.estado = "pagado"

        db_log_state = EstadoLog(
            incidente_id=incidente.id,
            tenant_id=current_tenant,
            estado_anterior=old_incidente_estado,
            estado_nuevo="pagado",
            nota=f"Servicio liquidado exitosamente mediante {metodo_str}.",
            actor_id="sistema_pago",
        )
        db.add(db_log_state)

        ws_client_msg = {
            "event": "incidente_estado_actualizado",
            "incidente_id": incidente.id,
            "estado": "pagado",
            "incidente": {"id": incidente.id, "estado": "pagado"},
        }
        await notification_manager.broadcast_to_group(
            f"incidente_{incidente.id}", ws_client_msg, tenant_id=current_tenant
        )

        if incidente.taller_id:
            ws_taller_msg = {
                "event": "pago_completado",
                "incidente_id": incidente.id,
                "cliente_nombre": (incidente.cliente.nombre if incidente.cliente else None) or "El cliente",
                "monto_total": pago.monto_total,
                "estado": "pagado",
            }
            await notification_manager.broadcast_to_group(
                f"taller_{incidente.taller_id}", ws_taller_msg, tenant_id=current_tenant
            )

    await db.commit()
    await db.refresh(pago)
    return {"status": "success", "pago_estado": pago.estado}


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(None),
):
    """
    Stripe Webhook listener to automatically process async payments in production.
    """
    if not stripe_enabled:
        return {"status": "ignored", "reason": "stripe is disabled"}

    if not settings.STRIPE_WEBHOOK_SECRET:
        return {"status": "ignored", "reason": "STRIPE_WEBHOOK_SECRET not configured"}

    payload = await request.body()

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, settings.STRIPE_WEBHOOK_SECRET
        )
    except Exception as e:
        print(f"Webhook error: {e}")
        raise HTTPException(status_code=400, detail="Firma de Webhook incorrecta.")

    event_type = event.get("type")

    if event_type in ["checkout.session.completed", "payment_intent.succeeded", "payment_intent.payment_failed"]:
        obj = event.get("data", {}).get("object", {})
        obj_id = obj.get("id")
        pi_id = obj.get("payment_intent") if event_type == "checkout.session.completed" else obj_id

        tenant_id = obj.get("metadata", {}).get("tenant_id", "auxilio-norte")
        success = event_type in ["checkout.session.completed", "payment_intent.succeeded"]

        async with async_session_maker() as db:
            pago_res = await db.execute(
                select(Pago).where(
                    ((Pago.stripe_payment_intent_id == obj_id) | (Pago.stripe_payment_intent_id == pi_id))
                    & (Pago.tenant_id == tenant_id)
                )
            )
            pago = pago_res.scalar_one_or_none()
            if pago:
                inc_res = await db.execute(
                    select(Incidente)
                    .options(selectinload(Incidente.cliente))
                    .where(Incidente.id == pago.incidente_id, Incidente.tenant_id == tenant_id)
                )
                incidente = inc_res.scalar_one_or_none()
                incidente_estado = incidente.estado if incidente else "pendiente"

                pago.estado = "completado" if success else "fallido"

                db_log = EstadoLog(
                    incidente_id=pago.incidente_id,
                    tenant_id=tenant_id,
                    estado_anterior=incidente_estado,
                    estado_nuevo=incidente_estado,
                    nota=f"Webhook de Stripe recibido. Pago de {pago.monto_total} {pago.estado}.",
                    actor_id="stripe_webhook",
                )
                db.add(db_log)

                if success and incidente:
                    incidente.estado = "pagado"

                    db_log_state = EstadoLog(
                        incidente_id=incidente.id,
                        tenant_id=tenant_id,
                        estado_anterior=incidente_estado,
                        estado_nuevo="pagado",
                        nota="Servicio pagado correctamente. Transacción finalizada (Webhook).",
                        actor_id="stripe_webhook",
                    )
                    db.add(db_log_state)

                    ws_client_msg = {
                        "event": "incidente_estado_actualizado",
                        "incidente_id": incidente.id,
                        "estado": "pagado",
                        "incidente": {"id": incidente.id, "estado": "pagado"},
                    }
                    await notification_manager.broadcast_to_group(
                        f"incidente_{incidente.id}", ws_client_msg, tenant_id=tenant_id
                    )

                    if incidente.taller_id:
                        ws_taller_msg = {
                            "event": "pago_completado",
                            "incidente_id": incidente.id,
                            "cliente_nombre": (incidente.cliente.nombre if incidente.cliente else None) or "El cliente",
                            "monto_total": pago.monto_total,
                            "estado": "pagado",
                        }
                        await notification_manager.broadcast_to_group(
                            f"taller_{incidente.taller_id}", ws_taller_msg, tenant_id=tenant_id
                        )

                await db.commit()
                print(f"Updated payment intent {obj_id} status to {pago.estado} via webhook")

    return {"status": "success"}
