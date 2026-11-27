"""Versioned normalized catalogue field vocabulary (not a web extraction parser)."""
VERSION = 'source-detail-v2'
ALIASES = {
    'amount': 'award_amount',
    'amount_value': 'award_amount_value',
    'currency': 'award_currency',
    'study_levels': 'education_levels',
    'year_of_study': 'eligible_years',
}
REASONS = {'not_published', 'extraction_failed', 'not_applicable', 'needs_review'}
