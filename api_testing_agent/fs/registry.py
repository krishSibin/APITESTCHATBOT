from db.models import APICollection as DBAPICollection
from fs.parser import APICollection

class APIRegistry:
    def __init__(self):
        self.collections: dict[str, APICollection] = {}

    def add_collection(self, collection: APICollection):
        self.collections[collection.name] = collection

    def get_collection(self, name: str) -> APICollection:
        return self.collections.get(name)

    def get_all(self):
        return list(self.collections.values())

    def update_db(self, db_session):
        for coll in self.collections.values():
            db_coll = db_session.query(DBAPICollection).filter_by(source_file=coll.source_file).first()
            if not db_coll:
                db_coll = DBAPICollection(
                    name=coll.name,
                    source_file=coll.source_file,
                    format=coll.format,
                    base_url=coll.base_url,
                    endpoint_count=len(coll.endpoints)
                )
                db_session.add(db_coll)
            else:
                db_coll.endpoint_count = len(coll.endpoints)
        db_session.commit()

registry = APIRegistry()
