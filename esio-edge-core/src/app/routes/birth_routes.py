from fastapi import APIRouter, Depends, HTTPException
from app.models.view_models import NodeBirthResponse, DeviceBirthResponse, BirthSource, BirthTag
from app.services.config_service import ConfigService
from app.core.db.historian import HistorianDB
from app.depends import get_config_service, get_historian_db

router = APIRouter()


def _build_birth_source(source, historian_db: HistorianDB) -> BirthSource:
    tags = []
    for tag in (source.tags or []):
        last = historian_db.conn.execute(
            "SELECT cooked, collected FROM measurements WHERE source_id = ? AND tag_id = ? ORDER BY collected DESC LIMIT 1",
            [source.id, str(tag.id)],
        ).fetchone()
        value = last[0] if last else tag.default_value
        collected = int(last[1].timestamp() * 1000) if last and last[1] else None
        tags.append(BirthTag(
            id=tag.id, key=tag.key, name=tag.name,
            type=tag.type, address=tag.address, engunit=tag.engunit,
            spb_alias=tag.id, default_value=tag.default_value,
            value=value, collected=collected,
        ))
    return BirthSource(name=source.name, alias=source.alias, channel=source.channel, tags=tags)


@router.get("/birth/node", response_model=NodeBirthResponse)
async def get_node_birth(
    config_service: ConfigService = Depends(get_config_service),
    historian_db: HistorianDB = Depends(get_historian_db),
):
    sources = await config_service.list_sources()
    # Need entities with tags — use get_source_entity per source
    birth_sources = []
    for s in sources:
        entity = await config_service.get_source_entity(s.name)
        if entity:
            birth_sources.append(_build_birth_source(entity, historian_db))
    return NodeBirthResponse(sources=birth_sources)


@router.get("/birth/device/{source_name}", response_model=DeviceBirthResponse)
async def get_device_birth(
    source_name: str,
    config_service: ConfigService = Depends(get_config_service),
    historian_db: HistorianDB = Depends(get_historian_db),
):
    entity = await config_service.get_source_entity(source_name)
    if not entity:
        raise HTTPException(404, f"Source '{source_name}' not found")
    return DeviceBirthResponse(source=_build_birth_source(entity, historian_db))
