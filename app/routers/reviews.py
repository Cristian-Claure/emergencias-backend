from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.sql import func
from typing import List

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.usuario import Usuario
from app.models.review import Review
from app.models.taller import Taller
from app.models.incidente import Incidente
from app.models.estado_log import EstadoLog
from app.schemas.review import ReviewCreate, ReviewOut
from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/reviews", tags=["reviews"])

@router.post("/", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def crear_review(
    review_in: ReviewCreate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Submits a rating and comment review for a workshop.
    Automatically recalculates and updates the workshop's aggregate rating.
    """
    if current_user.tipo != "cliente":
        raise HTTPException(status_code=403, detail="Solo los clientes pueden enviar calificaciones.")

    current_tenant = get_current_tenant()

    # 1. Verify incident exists
    inc_res = await db.execute(
        select(Incidente).where(
            Incidente.id == review_in.incidente_id,
            Incidente.tenant_id == current_tenant
        )
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    # Validate workshop pairing and incident completion state
    if str(incidente.taller_id) != str(review_in.taller_id):
        raise HTTPException(status_code=403, detail="Solo puedes calificar al taller que te atendió")
    if incidente.estado != "pagado":
        raise HTTPException(status_code=400, detail="Solo puedes calificar un servicio completado y pagado")

    # 2. Check if user already reviewed this incident to prevent multiple submissions
    rev_res = await db.execute(
        select(Review).where(
            Review.incidente_id == review_in.incidente_id,
            Review.tenant_id == current_tenant
        )
    )
    if rev_res.scalars().first():
        raise HTTPException(status_code=400, detail="Este incidente ya ha sido calificado.")

    # 3. Create the Review
    db_review = Review(
        tenant_id=current_tenant,
        incidente_id=review_in.incidente_id,
        taller_id=review_in.taller_id,
        cliente_id=current_user.id,
        calificacion=review_in.calificacion,
        comentario=review_in.comentario
    )
    db.add(db_review)
    await db.commit()

    # 4. Recalculate average rating of the Taller
    avg_res = await db.execute(
        select(func.avg(Review.calificacion)).where(
            Review.taller_id == review_in.taller_id,
            Review.tenant_id == current_tenant
        )
    )
    average_rating = avg_res.scalar() or 5.0
    # Round to 1 decimal place
    average_rating = round(float(average_rating), 1)

    # Update Taller profile
    taller_res = await db.execute(
        select(Taller).where(Taller.id == review_in.taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if taller:
        taller.rating = average_rating
        
    # Write EstadoLog
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=None,
        estado_nuevo=incidente.estado,
        nota=f"Cliente envió calificación de {review_in.calificacion} estrellas para el taller.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()
    await db.refresh(db_review)

    return db_review

@router.get("/taller/{taller_id}", response_model=List[ReviewOut])
async def list_reviews_taller(
    taller_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Lists reviews submitted for a specific workshop.
    """
    current_tenant = get_current_tenant()
    
    stmt = select(Review).where(
        Review.taller_id == taller_id,
        Review.tenant_id == current_tenant
    ).order_by(Review.created_at.desc())
    
    res = await db.execute(stmt)
    return res.scalars().all()
