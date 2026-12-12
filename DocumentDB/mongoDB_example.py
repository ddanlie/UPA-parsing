from os import environ
from pathlib import Path
from xml.etree import ElementTree

from pymongo import MongoClient
from pymongo.errors import OperationFailure


XML_PATH = Path(__file__).with_name("www.praha12.cz.xml")
"""
Repeated children atributy su optional, jediný povinný element je id. 
Čiže je povolené nechať event rozrobený, a následným teoretickým uložením "upsert" updatene záznam.
"""

REPEATED_CHILDREN = {
    ("dates", "date"),
    ("places", "place"),
    ("photos", "photo"),
    ("types", "type"),
    ("details", "url"),
}


def xml_value(element):
    if not len(element):
        return element.text or ""

    fields = {}
    for child in element:
        value = xml_value(child)
        if (element.tag, child.tag) in REPEATED_CHILDREN:
            fields.setdefault(child.tag, []).append(value)
        else:
            fields[child.tag] = value
    return fields


def read_events(path):
    root = ElementTree.parse(path).getroot()
    documents = {}
    for event in root.findall("event"):
        document = xml_value(event)
        event_id = int(document.pop("id"))
        if event_id in documents:
            raise ValueError(f"Duplicate event ID in {path.name}: {event_id}")
        documents[event_id] = {"_id": event_id, **document}
    return documents


def main():
    documents = read_events(XML_PATH)
    uri = environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017")
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        database = client["upa"]
        # Create the collection explicitly. MongoDB also creates the database as needed.
        database.command({"create": "events"})

        # Upserts insert missing events and replace existing events with the same ID.
        inserted = 0
        modified = 0
        for event_id, document in documents.items():
            result = database.command({
                "update": "events",
                "updates": [{"q": {"_id": event_id}, "u": document, "upsert": True}],
            })
            errors = result.get("writeErrors", [])
            error = errors[0] if errors else result.get("writeConcernError")
            if error:
                raise OperationFailure(error["errmsg"], error["code"], error)
            inserted += len(result.get("upserted", []))
            modified += result["nModified"]

        # Select up to five sports events and return only their IDs and names.
        result = database.command({
            "find": "events",
            "filter": {"types.type": {"$regex": "Sportovní akce"}},
            "projection": {"_id": 1, "name": 1},
            "sort": {"_id": 1},
            "limit": 5,
            "singleBatch": True,
        })

    print(f"Imported {len(documents)} events into upa.events ({inserted} inserted, {modified} modified).")
    print("Sports events:")
    for event in result["cursor"]["firstBatch"]:
        print(f"  {event['_id']}: {event.get('name', '(unnamed event)')}")


if __name__ == "__main__":
    main()
