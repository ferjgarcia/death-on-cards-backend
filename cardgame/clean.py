import os
import shutil

def clean_project(root_dir="."):
    """
    Delete __pycache__ and files .db from root_dir.
    """
    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Delete folders __pycache__
        if "__pycache__" in dirnames:
            pycache_path = os.path.join(dirpath, "__pycache__")
            print(f"Delete folder: {pycache_path}")
            shutil.rmtree(pycache_path, ignore_errors=True)

        # Delete .db files
        for filename in filenames:
            if filename.endswith(".db"):
                db_path = os.path.join(dirpath, filename)
                print(f"Delete file: {db_path}")
                os.remove(db_path)

if __name__ == "__main__":
    clean_project(".") 
