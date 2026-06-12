import math
import httpx
from typing import Dict, List, Any, Optional
from app.core.config import settings

class MapsService:
    def __init__(self):
        self.api_key = settings.GOOGLE_MAPS_API_KEY
        self.enabled = bool(self.api_key)
        if self.enabled:
            print("Google Maps/Routes Service enabled.")

    async def get_route_eta(
        self, 
        origin_lat: float, 
        origin_lng: float, 
        dest_lat: float, 
        dest_lng: float
    ) -> Dict[str, Any]:
        """
        Retrieves the distance (meters), duration (seconds), and polyline path between two points.
        Returns: { 'distancia_metros': float, 'duracion_segundos': float, 'polyline': str, 'points': list }
        """
        if not self.enabled:
            return self._calculate_mock_route(origin_lat, origin_lng, dest_lat, dest_lng)

        try:
            url = "https://routes.googleapis.com/directions/v2:computeRoutes"
            headers = {
                "Content-Type": "application/json",
                "X-Goog-Api-Key": self.api_key,
                "X-Goog-Fieldmask": "routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline"
            }
            
            payload = {
                "origin": {
                    "location": {
                        "latLng": {
                            "latitude": origin_lat,
                            "longitude": origin_lng
                        }
                    }
                },
                "destination": {
                    "location": {
                        "latLng": {
                            "latitude": dest_lat,
                            "longitude": dest_lng
                        }
                    }
                },
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE"
            }
            
            async with httpx.AsyncClient() as client:
                res = await client.post(url, json=payload, headers=headers, timeout=5.0)
                if res.status_code == 200:
                    data = res.json()
                    route = data.get("routes", [])[0]
                    
                    dist = float(route.get("distanceMeters", 0))
                    # Duration is returned as string like "450s"
                    dur_str = route.get("duration", "0s")
                    dur = float(dur_str.replace("s", "")) if "s" in dur_str else float(dur_str)
                    polyline = route.get("polyline", {}).get("encodedPolyline", "")
                    
                    return {
                        "distancia_metros": dist,
                        "duracion_segundos": dur,
                        "polyline": polyline,
                        "points": self._decode_polyline(polyline)
                    }
                else:
                    print(f"Routes API returned status {res.status_code}: {res.text}")
                    return self._calculate_mock_route(origin_lat, origin_lng, dest_lat, dest_lng)
        except Exception as e:
            print(f"Error calling Routes API: {e}. Using mock fallback.")
            return self._calculate_mock_route(origin_lat, origin_lng, dest_lat, dest_lng)

    def _calculate_mock_route(
        self, 
        lat1: float, 
        lng1: float, 
        lat2: float, 
        lng2: float
    ) -> Dict[str, Any]:
        """
        Calculates a straight-line Haversine distance, estimates duration assuming 35km/h speed,
        and interpolates points to simulate a driving route.
        """
        # Haversine formula
        R = 6371000.0  # Earth radius in meters
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lng2 - lng1)
        
        a = math.sin(delta_phi / 2.0)**2 + \
            math.cos(phi1) * math.cos(phi2) * \
            math.sin(delta_lambda / 2.0)**2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        distance = R * c
        
        # Assume driving speed of 35 km/h (9.72 m/s) in Santa Cruz city traffic
        speed_mps = 9.72
        duration = distance / speed_mps
        
        # Add a 30% detour factor to make the path feel realistic rather than straight line
        distance_adjusted = distance * 1.3
        duration_adjusted = duration * 1.3
        
        # Interpolate 10 points between origin and destination with minor random jitter
        # to simulate driving on streets instead of a straight flight path
        points = []
        steps = 10
        for i in range(steps + 1):
            t = i / steps
            lat = lat1 + t * (lat2 - lat1)
            lng = lng1 + t * (lng2 - lng1)
            
            # Jitter point slightly for non-ends
            if 0 < i < steps:
                # Add tiny shifts of up to 10 meters (~0.0001 degrees)
                jitter_lat = (math.sin(i * 2) * 0.00015)
                jitter_lng = (math.cos(i * 2) * 0.00015)
                lat += jitter_lat
                lng += jitter_lng
                
            points.append({"lat": lat, "lng": lng})
            
        return {
            "distancia_metros": round(distance_adjusted, 2),
            "duracion_segundos": round(duration_adjusted, 2),
            "polyline": "",  # Empty polyline, frontend will draw the raw coordinates from 'points'
            "points": points
        }

    def _decode_polyline(self, polyline_str: str) -> List[Dict[str, float]]:
        """
        Decodes a Google encoded polyline string to lat/lng points.
        """
        index, lat, lng = 0, 0, 0
        coordinates = []
        changes = {'latitude': 0, 'longitude': 0}

        # Google polyline encoding logic
        while index < len(polyline_str):
            for unit in ['latitude', 'longitude']:
                shift, result = 0, 0

                while True:
                    byte = ord(polyline_str[index]) - 63
                    index += 1
                    result |= (byte & 0x1f) << shift
                    shift += 5
                    if not byte >= 0x20:
                        break

                if result & 1:
                    changes[unit] = ~(result >> 1)
                else:
                    changes[unit] = (result >> 1)

            lat += changes['latitude']
            lng += changes['longitude']

            coordinates.append({
                'lat': lat / 100000.0,
                'lng': lng / 100000.0
            })

        return coordinates

maps_service = MapsService()
