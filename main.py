import os
from typing import List, Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import re

app = FastAPI(title="Infografik Üretici API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class InfographicRequest(BaseModel):
    text: str = Field(..., description="Kullanıcı metni (Türkçe destekli)")
    title: Optional[str] = Field(None, description="İnfografik başlığı")


class StatItem(BaseModel):
    label: str
    value: float


class Section(BaseModel):
    heading: Optional[str]
    bullets: List[str] = []


class ChartData(BaseModel):
    type: str  # bar | pie | donut
    items: List[StatItem]


class InfographicResponse(BaseModel):
    title: str
    subtitle: Optional[str]
    palette: List[str]
    sections: List[Section]
    highlight_stats: List[StatItem]
    chart: Optional[ChartData]


PALETTES = [
    ["#0ea5e9", "#38bdf8", "#0369a1", "#082f49", "#e2f3ff"],
    ["#22c55e", "#86efac", "#16a34a", "#052e1c", "#eafff2"],
    ["#f59e0b", "#fbbf24", "#b45309", "#451a03", "#fff7ed"],
    ["#a855f7", "#c084fc", "#6b21a8", "#2e1065", "#faf5ff"],
]


def detect_numbers(text: str) -> List[StatItem]:
    stats: List[StatItem] = []
    # Yüzdeler ve sayılar: %12, 45, 12.5 gibi
    percent_pattern = re.compile(r"%\s?(\d{1,3}(?:[\.,]\d+)?)")
    number_pattern = re.compile(r"(\d{1,3}(?:[\.,]\d+)?)\s*(?:adet|kisi|kişi|ürün|gün|ay|yıl|yil|TL|₺|milyon|bin)?", re.IGNORECASE)

    # Satır bazlı tarama
    for line in text.splitlines():
        line_clean = line.strip("-•* \t")
        if not line_clean:
            continue
        # yüzde
        m = percent_pattern.search(line_clean)
        if m:
            val = float(m.group(1).replace(",", "."))
            label = re.sub(percent_pattern, "", line_clean).strip(" :–-•")
            if label:
                stats.append(StatItem(label=label[:60], value=val))
                continue
        # yalın sayı
        m2 = number_pattern.search(line_clean)
        if m2:
            val = float(m2.group(1).replace(",", "."))
            label = number_pattern.sub("", line_clean).strip(" :–-•")
            if label:
                stats.append(StatItem(label=label[:60], value=val))
    return stats[:6]


def extract_sections(text: str) -> List[Section]:
    sections: List[Section] = []
    current: Section = Section(heading=None, bullets=[])

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Başlık gibi görünen satır
        if len(line) < 80 and (line.endswith(":") or re.match(r"^[A-ZÇĞİÖŞÜ].+", line)) and ("-" not in line[:2] and "•" not in line[:2]):
            # Yeni bölüm başlat
            if current.bullets:
                sections.append(current)
            current = Section(heading=line.rstrip(":"), bullets=[])
            continue
        # Madde işareti
        if line.startswith(("-", "•", "*")):
            bullet = line.lstrip("-•* ").strip()
            if bullet:
                current.bullets.append(bullet)
        else:
            # Normal satırı da madde gibi ekle
            current.bullets.append(line)

    if current.bullets:
        sections.append(current)

    # Çok uzun bölümleri sınırlı tut
    for s in sections:
        s.bullets = s.bullets[:6]
    return sections[:5]


def choose_chart(stats: List[StatItem]) -> Optional[ChartData]:
    if not stats:
        return None
    # Eğer yüzdeler 100'e yakınsa donut/pie daha uygun
    total = sum(x.value for x in stats)
    if 90 <= total <= 110:
        return ChartData(type="donut", items=stats[:5])
    # Aksi halde bar
    return ChartData(type="bar", items=stats[:5])


@app.get("/")
def read_root():
    return {"message": "Infografik Üretici API"}


@app.post("/api/infographic", response_model=InfographicResponse)
async def generate_infographic(req: InfographicRequest):
    text = req.text.strip()
    # Başlık tahmini: ilk boş olmayan satır
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    guessed_title = req.title or (lines[0][:80] if lines else "İnfografik")
    subtitle = lines[1][:100] if len(lines) > 1 else None

    sections = extract_sections(text)
    stats = detect_numbers(text)
    chart = choose_chart(stats)
    palette = PALETTES[hash(text) % len(PALETTES)]

    return InfographicResponse(
        title=guessed_title,
        subtitle=subtitle,
        palette=palette,
        sections=sections,
        highlight_stats=stats[:3],
        chart=chart,
    )


@app.get("/api/hello")
def hello():
    return {"message": "Hello from the backend API!"}


@app.get("/test")
def test_database():
    """Test endpoint to check if database is available and accessible"""
    response = {
        "backend": "✅ Running",
        "database": "❌ Not Available",
        "database_url": None,
        "database_name": None,
        "connection_status": "Not Connected",
        "collections": []
    }
    
    try:
        # Try to import database module
        from database import db
        
        if db is not None:
            response["database"] = "✅ Available"
            response["database_url"] = "✅ Configured"
            response["database_name"] = db.name if hasattr(db, 'name') else "✅ Connected"
            response["connection_status"] = "Connected"
            
            # Try to list collections to verify connectivity
            try:
                collections = db.list_collection_names()
                response["collections"] = collections[:10]  # Show first 10 collections
                response["database"] = "✅ Connected & Working"
            except Exception as e:
                response["database"] = f"⚠️  Connected but Error: {str(e)[:50]}"
        else:
            response["database"] = "⚠️  Available but not initialized"
            
    except ImportError:
        response["database"] = "❌ Database module not found (run enable-database first)"
    except Exception as e:
        response["database"] = f"❌ Error: {str(e)[:50]}"
    
    # Check environment variables
    import os
    response["database_url"] = "✅ Set" if os.getenv("DATABASE_URL") else "❌ Not Set"
    response["database_name"] = "✅ Set" if os.getenv("DATABASE_NAME") else "❌ Not Set"
    
    return response


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
