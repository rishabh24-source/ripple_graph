
import ast
import tokenize

from pathlib import Path


class PythonParser:

    @staticmethod
    def parse_file(file_path: Path, repository_root: Path) -> dict:
        """
        Parse a Python file and return its AST.
        """

        try:
            with tokenize.open(str(file_path)) as source_file:
                source = source_file.read()

            tree = ast.parse(
                source,
                filename=str(file_path)
            )

            relative_path = file_path.relative_to(
                repository_root
            )

            return {
                "status": "success",
                "file": relative_path.as_posix(),
                "source": source,
                "tree": tree,
                "error": None
            }

        except SyntaxError as error:

            return {
                "status": "error",
                "file": str(file_path),
                "source": None,
                "tree": None,
                "error": {
                    "type": "SyntaxError",
                    "message": error.msg,
                    "line": error.lineno,
                    "column": error.offset
                }
            }

        except (OSError, UnicodeError) as error:

            return {
                "status": "error",
                "file": str(file_path),
                "source": None,
                "tree": None,
                "error": {
                    "type": type(error).__name__,
                    "message": str(error)
                }
            }
