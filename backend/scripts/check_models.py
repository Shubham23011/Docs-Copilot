
from app.db.base import Base
from app.db import models

print("Registered database tables:")

for table_name in Base.metadata.tables:
    print(f"- {table_name}")

print("\nTotal tables:", len(Base.metadata.tables))
