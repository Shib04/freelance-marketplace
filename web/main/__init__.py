"""Main blueprint: projects, proposals, profile, workspace, reviews."""
from flask import Blueprint

bp = Blueprint("main", __name__)

from . import projects, proposals, profile, workspace, reviews  # noqa: E402,F401
