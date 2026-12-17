"""
Tryb pokazowy (DEMO_MODE): przykładowe dane wyceny, gdy Backend API nie ma danych
dla trasy albo nie odpowiada.

Dane są w tym samym formacie co odpowiedź Backend API (`data` z /api/route-pricing),
więc przechodzą przez te same funkcje przekształcające co dane prawdziwe.
Liczby są losowane, ale stałe dla danej trasy (ziarno z kodów), więc ta sama
trasa zawsze pokazuje to samo. Przewoźnicy, adresy i telefony są zmyślone.
"""
import json
import math
import os
import random
from datetime import date, timedelta

_COORDS = None

# Zmyślone firmy przewozowe (nie istniejące podmioty)
_CARRIERS = [
    ("Trans-Wisła Logistics", "PL"),
    ("Nordbahn Spedition", "DE"),
    ("Kargo Bałtyk Sp. z o.o.", "PL"),
    ("Alpenroute Transport", "AT"),
    ("Mazowsze Express Cargo", "PL"),
    ("Rheinland Fracht GmbH", "DE"),
    ("Silesia Road Partners", "PL"),
    ("Danubia Freight", "HU"),
]


def _load_coords():
    global _COORDS
    if _COORDS is not None:
        return _COORDS
    _COORDS = {}
    path = os.path.join(os.path.dirname(__file__), 'static', 'data', 'filtered_postal_codes.geojson')
    try:
        with open(path, encoding='utf-8') as f:
            for feat in json.load(f).get('features', []):
                p = feat.get('properties', {})
                key = f"{p.get('country_code', '')}{str(p.get('postal_code', ''))[:2]}"
                if key and p.get('latitude') is not None:
                    _COORDS.setdefault(key, (p['latitude'], p['longitude']))
    except Exception as e:
        print(f"⚠️ DEMO: nie wczytano współrzędnych: {e}")
    return _COORDS


def _road_distance_km(start, end, rng):
    coords = _load_coords()
    a, b = coords.get(start), coords.get(end)
    if not a or not b:
        return round(rng.uniform(450, 1400))
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    straight = 6371 * 2 * math.asin(math.sqrt(h))
    # Droga jest dłuższa od linii prostej; krótkie trasy relatywnie bardziej
    return max(30, round(straight * 1.22 + 15))


def _exchange_period(rng, distance, base, spread, offers_scale):
    """Średnie stawki z giełdy dla jednego okresu (7/30/90 dni)."""
    prices = {}
    totals = {}
    for key, factor in (('3_5t', 0.58), ('12t', 0.82), ('trailer', 1.0)):
        rate = round(base * factor * rng.uniform(1 - spread, 1 + spread), 2)
        prices[key] = rate
        totals[key] = float(round(rate * distance * rng.uniform(0.98, 1.02)))
    by_type = {
        '3_5t': max(1, int(rng.uniform(8, 40) * offers_scale)),
        '12t': max(1, int(rng.uniform(5, 25) * offers_scale)),
        'trailer': max(1, int(rng.uniform(20, 120) * offers_scale)),
    }
    return {
        'avg_price_per_km': prices,
        'total_price': totals,
        'offers_by_vehicle_type': by_type,
        'total_offers': sum(by_type.values()),
    }


def _historical(rng, distance, base):
    today = date.today()
    orders = []
    carriers = rng.sample(_CARRIERS, 6)
    stats = {}
    for order_type, mult, count in (('FTL', 1.0, rng.randint(9, 16)), ('LTL', 1.28, rng.randint(4, 9))):
        for _ in range(count):
            name, _country = rng.choice(carriers)
            # Zlecenia mają okrągłe kwoty, stawka za km wynika z kwoty
            amount = float(max(50, round(base * mult * rng.uniform(0.9, 1.1) * distance / 5) * 5))
            rate = round(amount / distance, 2)
            slug = name.split()[0].lower().replace('ł', 'l').replace('ś', 's').replace('-', '')
            orders.append({
                'order_date': (today - timedelta(days=rng.randint(3, 175))).isoformat(),
                'carrier_name': name,
                'order_type': order_type,
                'cargo_type': rng.choice(['Palety', 'Drobnica', 'Stal', 'Elektronika', 'Żywność (chłodnia)']),
                'carrier_price_per_km': rate,
                'carrier_amount': amount,
                'carrier_currency': 'EUR',
                'route_distance': distance,
                'carrier_email': f"spedycja@{slug}.example",
                'carrier_contact': f"+48 500 {rng.randint(100, 999)} {rng.randint(100, 999)}",
            })
            s = stats.setdefault(order_type, {}).setdefault(name, [])
            s.append((rate, amount))
    orders.sort(key=lambda o: o['order_date'], reverse=True)

    result = {'orders': orders}
    for order_type, per_carrier in stats.items():
        all_rates = [r for v in per_carrier.values() for r, _ in v]
        all_amounts = [a for v in per_carrier.values() for _, a in v]
        top = sorted(per_carrier.items(), key=lambda kv: -len(kv[1]))[:4]
        result[order_type] = {
            'avg_price_per_km': {'carrier': round(sum(all_rates) / len(all_rates), 2)},
            'total_price': {'carrier': round(sum(all_amounts) / len(all_amounts), 2)},
            'top_carriers': [
                {
                    'carrier_name': name,
                    'avg_carrier_price_per_km': round(sum(r for r, _ in v) / len(v), 2),
                    'avg_carrier_amount': round(sum(a for _, a in v) / len(v), 2),
                    'carrier_currency': 'EUR',
                    'order_count': len(v),
                }
                for name, v in top
            ],
        }
    return result


def demo_backend_data(start, end):
    """Odpowiedź w formacie Backend API (`data`) dla trasy start -> end, np. PL20 -> DE49."""
    rng = random.Random(f"{start}->{end}")
    distance = _road_distance_km(start, end, rng)
    # Krótsze trasy mają wyższą stawkę za km
    base = 1.05 + 55 / max(distance, 60) ** 0.75 + rng.uniform(-0.06, 0.08)

    timocom, transeu = {}, {}
    for days, spread, scale in ((7, 0.07, 0.3), (30, 0.05, 1.0), (90, 0.04, 2.6)):
        timocom[f"{days}d"] = _exchange_period(rng, distance, base, spread, scale)
        lorry = round(base * 1.04 * rng.uniform(0.95, 1.05), 2)
        transeu[f"{days}d"] = {
            'avg_price_per_km': {'lorry': lorry},
            'total_offers': max(1, int(rng.uniform(15, 90) * scale)),
        }

    return {
        'pricing': {
            'timocom': timocom,
            'transeu': transeu,
            'historical': {'180d': _historical(rng, distance, base * 0.97)},
        },
        'route_distance': {'distance_km': distance},
        'demo': True,
    }
