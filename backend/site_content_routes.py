"""Public, published website gallery and testimonial content."""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from db import SiteInvitationExample, SiteTestimonial, get_session

router = APIRouter(prefix="/api/site-content", tags=["site content"])
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_TESTIMONIALS_DIR = (_PROJECT_ROOT / "media" / "site-content" / "testimonials").resolve()


@router.get("")
def get_published_site_content():
    with get_session() as session:
        examples = (
            session.query(SiteInvitationExample)
            .filter(SiteInvitationExample.is_published.is_(True))
            .order_by(SiteInvitationExample.sort_order, SiteInvitationExample.created_at.desc())
            .all()
        )
        testimonials = (
            session.query(SiteTestimonial)
            .filter(SiteTestimonial.is_published.is_(True))
            .order_by(SiteTestimonial.sort_order, SiteTestimonial.created_at.desc())
            .all()
        )
        return {
            "examples": [
                {
                    "id": item.id,
                    "title": item.title,
                    "category": item.category,
                    "caption": item.caption,
                    "videoId": item.youtube_video_id,
                    "posterImage": f"https://img.youtube.com/vi/{item.youtube_video_id}/hqdefault.jpg",
                    "youtubeUrl": f"https://www.youtube.com/watch?v={item.youtube_video_id}",
                }
                for item in examples
            ],
            "testimonials": [
                {
                    "id": item.id,
                    "clientName": item.client_name,
                    "eventLabel": item.event_label,
                    "quote": item.quote,
                    "screenshotUrl": item.screenshot_url,
                }
                for item in testimonials
            ],
        }


@router.get("/testimonial-images/{filename}")
def get_testimonial_image(filename: str):
    if not re.fullmatch(r"[a-f0-9]{32}\.(?:png|jpg|webp)", filename):
        raise HTTPException(status_code=404, detail="Image not found.")
    path = (_TESTIMONIALS_DIR / filename).resolve()
    if path.parent != _TESTIMONIALS_DIR or not path.is_file():
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(path)
