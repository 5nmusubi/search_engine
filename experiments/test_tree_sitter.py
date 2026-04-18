# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "tree-sitter-language-pack==0.13.0",
# ]
# ///
import sys
from tree_sitter_language_pack import get_parser

def main():
    parser = get_parser("python")
    source = b'''
class SearchEngine:
    def __init__(self):
        """Init the engine."""
        pass
        
    def query(self, text: str):
        """Query the search engine with the given text."""
        return []
        
def parse_markdown():
    """Parse markdown file."""
    pass
'''
    tree = parser.parse(source)
    root = tree.root_node
    print(root.type)
    for child in root.children:
        print(f"{child.type}: {child.start_point} -> {child.end_point}")

if __name__ == "__main__":
    main()
