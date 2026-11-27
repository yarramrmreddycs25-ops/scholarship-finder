"""HTTP routes grouped by API domain; services remain framework independent where possible."""

from .blueprint import bp
from .scholarships import (
    scholarship_history,
    review_scholarship,
    scholarships,
    scholarship_facets,
    manual_import,
    update_scholarship_status,
)
from .profiles import (
    save_profile,
    read_profile,
    saved,
    applications,
    notifications,
    reminder_settings,
    notification_settings,
    unsubscribe,
)
from .recommendations import (
    recommend,
    needy_recommendations,
    model_metrics,
    train_endpoint,
)
from .web import index, style, script, status, too_large

from . import authentication
from . import admin_review

from . import details
from . import content_lab
from . import ranking_lab
from . import academic_advisor
from . import ui
from . import managed_scholarships
from . import admin_notifications
from . import gap_analyzer
