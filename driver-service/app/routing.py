from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_session
from models import DriversORM
from repositories import DriversRepository
from schemas import (
    DriverCreate,
    DriverOfferRead,
    DriverResponse,
    DriverResponseSchema,
    DriverUpdateLocationSchema,
    DriverUpdateStatusSchema,
)
from security import get_current_user_id
from service import DriverService

router = APIRouter(prefix="/drivers")


@router.post("/", response_model=DriverResponse, status_code=201, include_in_schema=False)
@router.post("", response_model=DriverResponse, status_code=201)
async def create_driver(
    payload: DriverCreate,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    if not settings.ALLOW_TEST_DRIVER_REGISTRATION:
        raise HTTPException(404, "Тестовая регистрация водителей недоступна")
    return await DriverService(session).create_driver(user_id, payload)


async def get_current_driver(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> DriversORM:
    driver = await DriversRepository(session).get_current_driver(user_id)
    if driver is None:
        raise HTTPException(403, "Аккаунт не привязан к профилю водителя")
    return driver


async def get_owned_driver(
    driver_id: int,
    driver: DriversORM = Depends(get_current_driver),
) -> DriversORM:
    if driver.id != driver_id:
        raise HTTPException(403, "Доступ к профилю запрещён")
    return driver


@router.post("/status/{driver_id}", response_model=DriverResponseSchema)
async def update_status_drivers(
    payload: DriverUpdateStatusSchema,
    driver: DriversORM = Depends(get_owned_driver),
    session: AsyncSession = Depends(get_session),
):
    return await DriverService(session).update_status(
        driver.id, payload.status, lat=payload.lat, lon=payload.lon
    )


@router.post("/location/{driver_id}", response_model=DriverResponseSchema)
async def update_drivers_location(
    payload: DriverUpdateLocationSchema,
    driver: DriversORM = Depends(get_owned_driver),
    session: AsyncSession = Depends(get_session),
):
    return await DriverService(session).update_local(driver.id, payload.lat, payload.lon)


@router.get("/{driver_id}", response_model=DriverResponse)
async def get_drivers_driver_id(driver: DriversORM = Depends(get_owned_driver)):
    return driver


@router.get("/offers/me", response_model=list[DriverOfferRead])
async def list_my_offers(
    driver: DriversORM = Depends(get_current_driver),
    session: AsyncSession = Depends(get_session),
):
    return await DriversRepository(session).list_offers(driver.id)


@router.post("/offers/{offer_id}/accept", status_code=status.HTTP_202_ACCEPTED)
async def accept_offer(
    offer_id: int,
    driver: DriversORM = Depends(get_current_driver),
    session: AsyncSession = Depends(get_session),
):
    return await DriverService(session).accept_offer(offer_id=offer_id, driver_id=driver.id)
