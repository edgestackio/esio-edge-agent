from typing import List
from fastapi import APIRouter, Depends, HTTPException
from app.models.view_models import (
    DriverModel, DriverResponse,
    ProtocolModel, ProtocolResponse,
    ProcessorTypeModel, ProcessorTypeResponse,
    ChannelModel, ChannelResponse,
    PrototypeModel, PrototypeResponse,
    SourceModel, SourceResponse,
    TagModel, TagResponse,
    AlarmModel, AlarmResponse,
    DeadbandModel, DeadbandResponse,
)
from app.services.config_service import ConfigService
from app.depends import get_config_service

router = APIRouter()

# ── Drivers ───────────────────────────────────────────────────────────────────

@router.get("/drivers", response_model=List[DriverResponse])
async def list_drivers(service: ConfigService = Depends(get_config_service)):
    return await service.list_drivers()

@router.get("/drivers/{name}", response_model=DriverResponse)
async def get_driver(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_driver(name)
    if not result:
        raise HTTPException(404, f"Driver '{name}' not found")
    return result

@router.post("/drivers", response_model=DriverResponse, status_code=201)
async def create_driver(model: DriverModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_driver(model)

@router.put("/drivers/{name}", response_model=DriverResponse)
async def update_driver(name: str, model: DriverModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_driver(name, model)
    if not result:
        raise HTTPException(404, f"Driver '{name}' not found")
    return result

@router.delete("/drivers/{name}", status_code=204)
async def delete_driver(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_driver(name):
        raise HTTPException(404, f"Driver '{name}' not found")

# ── Protocols ─────────────────────────────────────────────────────────────────

@router.get("/protocols", response_model=List[ProtocolResponse])
async def list_protocols(service: ConfigService = Depends(get_config_service)):
    return await service.list_protocols()

@router.get("/protocols/{name}", response_model=ProtocolResponse)
async def get_protocol(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_protocol(name)
    if not result:
        raise HTTPException(404, f"Protocol '{name}' not found")
    return result

@router.post("/protocols", response_model=ProtocolResponse, status_code=201)
async def create_protocol(model: ProtocolModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_protocol(model)

@router.put("/protocols/{name}", response_model=ProtocolResponse)
async def update_protocol(name: str, model: ProtocolModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_protocol(name, model)
    if not result:
        raise HTTPException(404, f"Protocol '{name}' not found")
    return result

@router.delete("/protocols/{name}", status_code=204)
async def delete_protocol(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_protocol(name):
        raise HTTPException(404, f"Protocol '{name}' not found")

# ── Processor Types ───────────────────────────────────────────────────────────

@router.get("/processor-types", response_model=List[ProcessorTypeResponse])
async def list_processor_types(service: ConfigService = Depends(get_config_service)):
    return await service.list_processor_types()

@router.get("/processor-types/{name}", response_model=ProcessorTypeResponse)
async def get_processor_type(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_processor_type(name)
    if not result:
        raise HTTPException(404, f"ProcessorType '{name}' not found")
    return result

@router.post("/processor-types", response_model=ProcessorTypeResponse, status_code=201)
async def create_processor_type(model: ProcessorTypeModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_processor_type(model)

@router.put("/processor-types/{name}", response_model=ProcessorTypeResponse)
async def update_processor_type(name: str, model: ProcessorTypeModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_processor_type(name, model)
    if not result:
        raise HTTPException(404, f"ProcessorType '{name}' not found")
    return result

@router.delete("/processor-types/{name}", status_code=204)
async def delete_processor_type(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_processor_type(name):
        raise HTTPException(404, f"ProcessorType '{name}' not found")

# ── Channels ──────────────────────────────────────────────────────────────────

@router.get("/channels", response_model=List[ChannelResponse])
async def list_channels(service: ConfigService = Depends(get_config_service)):
    return await service.list_channels()

@router.get("/channels/{name}", response_model=ChannelResponse)
async def get_channel(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_channel(name)
    if not result:
        raise HTTPException(404, f"Channel '{name}' not found")
    return result

@router.post("/channels", response_model=ChannelResponse, status_code=201)
async def create_channel(model: ChannelModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_channel(model)

@router.put("/channels/{name}", response_model=ChannelResponse)
async def update_channel(name: str, model: ChannelModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_channel(name, model)
    if not result:
        raise HTTPException(404, f"Channel '{name}' not found")
    return result

@router.delete("/channels/{name}", status_code=204)
async def delete_channel(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_channel(name):
        raise HTTPException(404, f"Channel '{name}' not found")

# ── Prototypes ────────────────────────────────────────────────────────────────

@router.get("/prototypes", response_model=List[PrototypeResponse])
async def list_prototypes(service: ConfigService = Depends(get_config_service)):
    return await service.list_prototypes()

@router.get("/prototypes/{name}", response_model=PrototypeResponse)
async def get_prototype(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_prototype(name)
    if not result:
        raise HTTPException(404, f"Prototype '{name}' not found")
    return result

@router.post("/prototypes", response_model=PrototypeResponse, status_code=201)
async def create_prototype(model: PrototypeModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_prototype(model)

@router.put("/prototypes/{name}", response_model=PrototypeResponse)
async def update_prototype(name: str, model: PrototypeModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_prototype(name, model)
    if not result:
        raise HTTPException(404, f"Prototype '{name}' not found")
    return result

@router.delete("/prototypes/{name}", status_code=204)
async def delete_prototype(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_prototype(name):
        raise HTTPException(404, f"Prototype '{name}' not found")

# ── Sources ───────────────────────────────────────────────────────────────────

@router.get("/sources", response_model=List[SourceResponse])
async def list_sources(service: ConfigService = Depends(get_config_service)):
    return await service.list_sources()

@router.get("/sources/{name}", response_model=SourceResponse)
async def get_source(name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_source(name)
    if not result:
        raise HTTPException(404, f"Source '{name}' not found")
    return result

@router.post("/sources", response_model=SourceResponse, status_code=201)
async def create_source(model: SourceModel, service: ConfigService = Depends(get_config_service)):
    return await service.create_source(model)

@router.put("/sources/{name}", response_model=SourceResponse)
async def update_source(name: str, model: SourceModel, service: ConfigService = Depends(get_config_service)):
    result = await service.update_source(name, model)
    if not result:
        raise HTTPException(404, f"Source '{name}' not found")
    return result

@router.delete("/sources/{name}", status_code=204)
async def delete_source(name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_source(name):
        raise HTTPException(404, f"Source '{name}' not found")

# ── Tags ──────────────────────────────────────────────────────────────────────

@router.get("/sources/{source_name}/tags", response_model=List[TagResponse])
async def list_tags(source_name: str, service: ConfigService = Depends(get_config_service)):
    return await service.list_tags(source_name)

@router.get("/sources/{source_name}/tags/{tag_name}", response_model=TagResponse)
async def get_tag(source_name: str, tag_name: str, service: ConfigService = Depends(get_config_service)):
    result = await service.get_tag(source_name, tag_name)
    if not result:
        raise HTTPException(404, f"Tag '{tag_name}' in source '{source_name}' not found")
    return result

@router.post("/sources/{source_name}/tags", response_model=TagResponse, status_code=201)
async def create_tag(source_name: str, model: TagModel, service: ConfigService = Depends(get_config_service)):
    result = await service.create_tag(source_name, model)
    if not result:
        raise HTTPException(404, f"Source '{source_name}' not found")
    return result

@router.delete("/sources/{source_name}/tags/{tag_name}", status_code=204)
async def delete_tag(source_name: str, tag_name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_tag(source_name, tag_name):
        raise HTTPException(404, f"Tag '{tag_name}' not found in source '{source_name}'")

# ── Alarms ────────────────────────────────────────────────────────────────────

@router.post("/sources/{source_name}/tags/{tag_name}/alarms", response_model=AlarmResponse, status_code=201)
async def create_alarm(source_name: str, tag_name: str, model: AlarmModel, service: ConfigService = Depends(get_config_service)):
    result = await service.create_alarm(source_name, tag_name, model)
    if not result:
        raise HTTPException(404, f"Source/tag not found: {source_name}/{tag_name}")
    return result

@router.delete("/alarms/{alarm_id}", status_code=204)
async def delete_alarm(alarm_id: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_alarm(alarm_id):
        raise HTTPException(404, f"Alarm '{alarm_id}' not found")

# ── Deadbands ─────────────────────────────────────────────────────────────────

@router.put("/sources/{source_name}/tags/{tag_name}/deadband", response_model=DeadbandResponse)
async def set_deadband(source_name: str, tag_name: str, model: DeadbandModel, service: ConfigService = Depends(get_config_service)):
    result = await service.set_deadband(source_name, tag_name, model)
    if not result:
        raise HTTPException(404, f"Source/tag not found: {source_name}/{tag_name}")
    return result

@router.delete("/sources/{source_name}/tags/{tag_name}/deadband", status_code=204)
async def delete_deadband(source_name: str, tag_name: str, service: ConfigService = Depends(get_config_service)):
    if not await service.delete_deadband(source_name, tag_name):
        raise HTTPException(404, f"Deadband not found for {source_name}/{tag_name}")
