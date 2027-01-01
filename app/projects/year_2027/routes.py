from flask import Blueprint, render_template

from app.utils.logging import log_project_visit

year_2027_bp = Blueprint(
    "year_2027",
    __name__,
    url_prefix="/2027",
    template_folder="templates",
    static_folder="static",
    static_url_path="/2027/static",
)


@year_2027_bp.route("/")
def index():
    """Show how much of 2027 has elapsed."""
    log_project_visit("year_2027", "2027")
    return render_template("year_2027/index.html")
