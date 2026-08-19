import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Business


async def test():

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            select(Business)
        )

        business = result.scalars().first()

        print("Business Profile:")

        if business:
            print("ID:", business.id)
            print("Name:", business.name)
            print("Phone:", business.phone)
            print("Industry:", business.industry)
            print("Status:", business.status)
        else:
            print("None")


if __name__ == "__main__":
    asyncio.run(test())