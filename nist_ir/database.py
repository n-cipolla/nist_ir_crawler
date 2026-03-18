from sqlalchemy import create_engine, Column, String, Boolean, Integer, Float
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()

class Molecule(Base):
    __tablename__ = 'nist_molecules'

    cas_number        = Column(String,  primary_key=True)
    name              = Column(String)
    formula           = Column(String)
    smiles            = Column(String)
    selfies           = Column(String)
    molecular_weight  = Column(Float)
    collection_method = Column(String)
    download_link     = Column(String)
    ir_processed      = Column(Boolean, default=False)
    ir_error          = Column(String(256), nullable=True)
    hdf5_index_selfies = Column(Integer, nullable=True)


def get_session(db_path: str):
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)