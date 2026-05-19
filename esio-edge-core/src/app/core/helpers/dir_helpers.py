"""
Directory search utilities for locating project resources at runtime.

WHY this file exists:
  The working directory when running a FastAPI service varies: development runs
  from the project root, Docker containers run from different paths, tests may
  run from src/. Hard-coding paths like "../templates" breaks in at least one
  of these environments.

  These helpers walk UP the directory tree from any starting point to find a
  named directory or the directory containing a specific file. This makes
  resource discovery (templates, static files, alembic.ini) robust regardless
  of where the process was started.

USAGE:
  # Find the 'templates' directory from anywhere within the project tree
  templates_path = find_dir(os.path.abspath("."), "templates")

  # Find the directory containing alembic.ini (project root)
  project_root = find_dir_with_file(os.path.dirname(__file__), "alembic.ini")
"""
import os


def find_dir(base_dir: str, dirname: str) -> str:
    """
    Search for a directory by walking UP the directory tree.

    Args:
        base_dir: Starting directory for the search
        dirname: Name of directory to find

    Returns:
        Absolute path to the directory if found, None otherwise
    """
    # Normalize the base directory
    base_dir = os.path.abspath(base_dir)

    # Check if we've reached the root
    parent = os.path.dirname(base_dir)
    if parent == base_dir:  # We're at root
        return None

    # Check if dirname exists directly under base_dir
    target_path = os.path.join(base_dir, dirname)
    if os.path.exists(target_path) and os.path.isdir(target_path):
        return os.path.abspath(target_path)

    # If not found, go up one level and try again
    return find_dir(parent, dirname)


def find_dir_with_file(base_dir: str, filename: str) -> str:
    """
    Search for a directory containing a specific file by walking UP the tree.

    Args:
        base_dir: Starting directory for the search
        filename: Name of file to find

    Returns:
        Absolute path to the directory containing the file, None otherwise
    """
    # Normalize the base directory
    base_dir = os.path.abspath(base_dir)

    # Check if we've reached the root
    parent = os.path.dirname(base_dir)
    if parent == base_dir:  # We're at root
        return None

    # Check if the file exists directly in base_dir
    target_path = os.path.join(base_dir, filename)
    if os.path.exists(target_path) and os.path.isfile(target_path):
        return os.path.abspath(base_dir)

    # If not found, go up one level and try again
    return find_dir_with_file(parent, filename)
