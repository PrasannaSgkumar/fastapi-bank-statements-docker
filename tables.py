from app.database import Base, engine
from app.models import User, Transaction, StatementRequest



Base.metadata.create_all(bind=engine)