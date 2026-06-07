import os
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from fs.parser import parse_auto
from fs.registry import registry
from config import API_ROOT_FOLDER

class APIFolderHandler(FileSystemEventHandler):
    def process_file(self, event):
        if event.is_directory:
            return
        if event.src_path.endswith((".json", ".yaml", ".yml")):
            try:
                coll = parse_auto(event.src_path)
                if coll:
                    registry.add_collection(coll)
                    print(f"Parsed and updated {event.src_path}")
            except Exception as e:
                print(f"Failed to parse {event.src_path}: {e}")

    def on_created(self, event):
        self.process_file(event)

    def on_modified(self, event):
        self.process_file(event)

def start_watcher():
    if not os.path.exists(API_ROOT_FOLDER):
        os.makedirs(API_ROOT_FOLDER)
        
    for root, _, files in os.walk(API_ROOT_FOLDER):
        for file in files:
            if file.endswith((".json", ".yaml", ".yml")):
                path = os.path.join(root, file)
                try:
                    coll = parse_auto(path)
                    if coll:
                        registry.add_collection(coll)
                except:
                    pass

    observer = Observer()
    handler = APIFolderHandler()
    observer.schedule(handler, API_ROOT_FOLDER, recursive=True)
    observer.start()
    return observer
