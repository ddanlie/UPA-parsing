from os import environ
from pathlib import Path
from xml.etree import ElementTree

from pymongo import MongoClient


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
        document["_id"] = event_id
        documents[event_id] = document
    return documents


def main():
    documents = read_events(XML_PATH)
    uri = environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017")
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        events = client["upa"]["events"]
        for event_id, document in documents.items():
            events.replace_one({"_id": event_id}, document, upsert=True)

    print(f"Imported {len(documents)} events into upa.events.")


if __name__ == "__main__":
    main()
