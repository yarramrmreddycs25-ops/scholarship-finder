"""Read-only authenticated what-if planning; never changes profiles or scholarships."""
from flask import jsonify,request,send_from_directory
from ..config import BASE
from ..database import Session
from ..profiles import current_profile,get_profile_id
from ..academic_advisor import advise
from .blueprint import bp
from .recommendations import catalogue_items


@bp.get('/academic-advisor.js')
def academic_advisor_script():return send_from_directory(BASE,'academic_advisor.js')


@bp.route('/api/academic-advisor',methods=['GET','POST'])
def academic_advisor():
    body={} if request.method=='GET' else request.get_json(silent=True)
    allowed={'target_cgpa','target_percentage','completed_credits','remaining_credits'}
    if not isinstance(body,dict) or set(body)-allowed:return jsonify({'error':'Only hypothetical target_cgpa, target_percentage and completed/remaining credits are accepted; saved profile ownership comes from your session.'}),400
    try:
        with Session() as db:
            profile=current_profile(db,get_profile_id())
            result=advise(profile,catalogue_items(db),**body)
        return jsonify(result)
    except ValueError as exc:return jsonify({'error':str(exc)}),400
