"""Synthetic software journeys through real HTTP/auth, never real verification or ML metrics."""
from pathlib import Path
import secrets
import time
from playwright.sync_api import expect

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'reports'


def login(page, live, role):
    page.goto(live['base']+'/auth')
    page.locator('#authEmail').fill(live['credentials'][role]['email'])
    page.locator('#authPassword').fill(live['credentials'][role]['password'])
    page.get_by_role('button',name='Sign in',exact=True).click()
    expect(page.locator('#logoutBtn')).to_be_visible()


def navigate(page,key):
    # Actual workspace navigation on both desktop and mobile.
    if page.locator('#menuToggle').is_visible():page.locator('#menuToggle').click()
    page.locator('[data-nav="'+key+'"]').click()
    expect(page.locator('[data-view="'+key+'"]')).to_be_visible()


def profile(page):
    fields={'name':'Synthetic E2E Student','course':'B.Tech','education_level':'Undergraduate','year_of_study':'2',
            'academic_year':'2026-27','state':'Karnataka','category':'SC','percentage':'80','cgpa':'7.5','cgpa_scale':'10','annual_income':'250000'}
    for key,value in fields.items():page.locator('#profileForm [name="'+key+'"]').fill(value)
    page.locator('#saveProfileBtn').click()
    expect(page.locator('#profileSaveStatus')).to_contain_text('saved',ignore_case=True)


def test_manual_import_and_explicit_correction_stay_in_review(page,live_app):
    import json
    login(page,live_app,'admin')
    page.goto(live_app['base']+'/admin/review')
    page.get_by_text('Import reviewed official scholarship material',exact=True).click()
    page.locator('#importOfficialUrl').fill('https://example.org/official')
    page.locator('#importRightsNote').fill('Isolated browser software fixture. No real scholarship or actual material rights are claimed.')
    page.locator('#importRightsConfirmed').check()
    name='Browser Manual Review Award '+secrets.token_hex(4)
    page.locator('#importRecords').fill(json.dumps([{'name':name,'provider':'Software test board','description':'Isolated browser import test only.','source_url':'https://example.org/official','application_url':None,'deadline':None}]))
    page.get_by_role('button',name='Import into review queue',exact=True).click()
    expect(page.locator('#importMessage')).to_contain_text('"imported":1')
    page.locator('#queueSearch').fill(name)
    page.get_by_role('button',name='Filter records',exact=True).click()
    page.locator('#queueRows').get_by_role('row').filter(has_text=name).get_by_role('button',name='Inspect',exact=True).click()
    page.get_by_text('Correct scholarship content',exact=True).click()
    content=json.loads(page.locator('#contentCorrection').input_value())
    content['description']='Explicit corrected browser software case; never a real scholarship.'
    page.locator('#contentCorrection').fill(json.dumps(content))
    page.locator('#contentCorrectionNote').fill('Correcting an isolated software fixture while preserving previous values and audit evidence.')
    page.get_by_role('button',name='Save correction and return to review',exact=True).click()
    expect(page.locator('#reviewMessage')).to_contain_text('Correction saved; status needs_review')
    page.reload()
    page.locator('#queueSearch').fill(name)
    page.get_by_role('button',name='Filter records',exact=True).click()
    page.locator('#queueRows').get_by_role('row').filter(has_text=name).get_by_role('button',name='Inspect',exact=True).click()
    expect(page.locator('#reviewEvidence')).to_contain_text(content['description'])
    page.screenshot(path=str(REPORTS/'task17-admin-manual-review.png'),full_page=True)


def test_simple_manual_scholarship_form_saves_evidence_and_unknowns_pending(page,live_app):
    import json
    login(page,live_app,'admin')
    page.goto(live_app['base']+'/admin/review')
    page.get_by_text('Import reviewed official scholarship material',exact=True).click()
    name='E2E structured scholarship '+secrets.token_hex(4)
    page.locator('#manualName').fill(name)
    page.locator('#manualProvider').fill('Synthetic software test provider')
    page.locator('#manualDescription').fill('Synthetic browser fixture only; never a real scholarship.')
    page.locator('#manualAward').fill('INR 12,000 per annum')
    page.locator('#manualEducation').fill('Class IX')
    page.locator('#manualDeadline').fill('2026-10-31')
    page.locator('#manualSource').fill('https://example.org/announcement')
    page.locator('#manualDetails').fill('https://example.org/announcement/scholarship')
    page.locator('#manualEvidence').fill(json.dumps({'name':'Synthetic exact evidence excerpt'}))
    page.locator('#manualMissing').fill(json.dumps({'application_url':'needs_review'}))
    page.locator('#importRightsNote').fill('Synthetic browser permission text only. No real source or reuse claim.')
    page.locator('#importRightsConfirmed').check()
    page.get_by_role('button',name='Save pending candidate',exact=True).click()
    expect(page.locator('#importMessage')).to_contain_text('Saved 1 new candidate')
    page.locator('#queueSearch').fill(name)
    page.get_by_role('button',name='Filter records',exact=True).click()
    page.locator('#queueRows').get_by_role('row').filter(has_text=name).get_by_role('button',name='Inspect',exact=True).click()
    expect(page.locator('#reviewEvidence')).to_contain_text('needs_review')
    expect(page.locator('#reviewEvidence')).to_contain_text('Synthetic exact evidence excerpt')




def test_public_explorer_only_verified_and_real_filters(page,live_app):
    page.goto(live_app['base']+'/#explore')
    expect(page.locator('#scholarshipList')).to_contain_text('Browser Merit Award')
    expect(page.locator('#scholarshipList')).not_to_contain_text('Demo ')
    expect(page.locator('#scholarshipList')).not_to_contain_text('Advertisement')
    page.locator('#searchInput').fill('NoSuchAwardForE2E')
    expect(page.locator('#scholarshipList')).to_contain_text('No verified results')
    page.locator('#searchInput').fill('Merit')
    expect(page.locator('#scholarshipList article')).to_have_count(1)
    details=page.get_by_role('link',name='View details',exact=True)
    details.click()
    expect(page.get_by_role('link',name='View Official Scholarship ↗')).to_have_attribute('href','https://provider.example/awards/academic')
    expect(page.get_by_role('link',name='Apply Now ↗')).to_have_attribute('href','https://apply.example/academic')
    # Intercept external .example requests: verify popup targets without fetching any provider.
    page.context.route('https://**.example/**',lambda route:route.fulfill(status=200,body='OFFLINE DESTINATION TEST ONLY'))
    with page.expect_popup() as popup:page.get_by_role('link',name='View Official Scholarship ↗').click()
    assert popup.value.url=='https://provider.example/awards/academic';popup.value.close()
    with page.expect_popup() as popup:page.get_by_role('link',name='Apply Now ↗').click()
    assert popup.value.url=='https://apply.example/academic';popup.value.close()
    page.screenshot(path=str(REPORTS/'task14-details.png'),full_page=True)


def test_registration_profile_eligibility_recommendations_gpa_saved_tracking(page,live_app):
    page.goto(live_app['base']+'/auth?mode=register')
    email='e2e-'+secrets.token_hex(6)+'@example.test';password=secrets.token_urlsafe(24)
    page.locator('#authEmail').fill(email);page.locator('#authPassword').fill(password)
    page.locator('#authSubmit').click()
    expect(page.locator('#logoutBtn')).to_be_visible()
    navigate(page,'profile');profile(page)
    page.reload();expect(page.locator('#profileForm [name="cgpa"]')).to_have_value('7.5')
    navigate(page,'recommendations')
    expect(page.get_by_role('heading',name="Scholarships you're eligible for (1)",exact=True)).to_be_visible()
    expect(page.get_by_role('heading',name='Other scholarships that may suit you (1)',exact=True)).to_be_visible()
    expect(page.get_by_role('heading',name='Ineligible opportunities (2)',exact=True)).to_have_count(0)
    page.screenshot(path=str(REPORTS/'task14-recommendations.png'),full_page=True)
    navigate(page,'advisor');page.locator('#loadAcademicAdvisor').click()
    page.locator('#advisorTargetCgpa').fill('8')
    page.get_by_role('spinbutton',name='Completed credits (optional)',exact=True).fill('60')
    page.get_by_role('spinbutton',name='Remaining credits (optional)',exact=True).fill('60')
    page.get_by_role('button',name='Explore without saving grades').click()
    expect(page.locator('#academicCreditProjection')).to_contain_text('8.5 / 10')
    expect(page.locator('#academicAdvisorResults')).to_contain_text('academic gap: +0.5')
    page.screenshot(path=str(REPORTS/'task14-advisor.png'),full_page=True)
    navigate(page,'explore');page.locator('#searchInput').fill('Merit');expect(page.locator('#scholarshipList article')).to_have_count(1)
    page.get_by_role('button',name='♡ Save',exact=True).click()
    navigate(page,'saved');expect(page.locator('#savedList')).to_contain_text('Browser Merit Award')
    page.get_by_role('link',name='View details',exact=True).click()
    page.locator('#detailsTrackingForm select').select_option('Applied')
    page.get_by_role('button',name='Save application status').click()
    expect(page.locator('#detailsTrackingMessage')).to_contain_text('saved')
    page.reload();expect(page.locator('#detailsTrackingForm select')).to_have_value('Applied')
    page.get_by_role('link',name='Overview',exact=True).click();navigate(page,'tracking')
    expect(page.locator('#applicationList')).to_contain_text('Current status: Applied')
    expect(page.locator('#applicationList')).to_contain_text('Deadline:')
    # New account really logs out and logs back in through the UI.
    page.locator('#logoutBtn').click();page.goto(live_app['base']+'/auth')
    page.locator('#authEmail').fill(email);page.locator('#authPassword').fill(password);page.locator('#authSubmit').click()
    expect(page.locator('#logoutBtn')).to_be_visible();navigate(page,'profile')
    expect(page.locator('#profileForm [name="percentage"]')).to_have_value('80')


def test_unauthorized_and_admin_review(page,live_app):
    base=live_app['base']
    assert page.request.get(base+'/api/profile').status==401
    assert page.request.get(base+'/api/admin/diagnostics').status==401
    login(page,live_app,'student')
    assert page.request.get(base+'/api/admin/diagnostics').status==403
    # Missing CSRF is rejected even for an authenticated client.
    assert page.request.post(base+'/api/profile',data={'name':'must not save'}).status==400
    page.locator('#logoutBtn').click();login(page,live_app,'admin')
    page.goto(base+'/admin/review')
    page.locator('#queueSearch').fill('Browser Pending Candidate');page.get_by_role('button',name='Filter records').click()
    expect(page.locator('#queueRows tr')).to_have_count(1)
    page.get_by_role('button',name='Inspect',exact=True).click()
    page.locator('#reviewNote').fill('Synthetic software review only. Not real source verification or a scholarship award.')
    page.locator('#reviewEvidenceUrl').fill('https://source.example/pending')
    page.locator('#sourceChecked').check();page.locator('#educationEligibilityChecked').check();page.locator('#reuseRightsConfirmed').check();page.get_by_role('button',name='Approve for publication').click()
    expect(page.locator('#reviewDetail')).to_contain_text('Stored: verified')
    page.screenshot(path=str(REPORTS/'task14-admin-review.png'),full_page=True)
    # Synthetic review tests the workflow only; this never promotes a real record.
    page.goto(base+'/#models');expect(page.locator('#modelOverview')).to_contain_text('ML not active')


def test_responsive_navigation_all_workspace_pages(page,live_app):
    login(page,live_app,'admin')
    for width in (320,390,768,1440):
        page.set_viewport_size({'width':width,'height':900})
        for key in ('home','explore','profile','recommendations','advisor','saved','tracking','models'):
            navigate(page,key)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(width,key)
        assert page.locator('.admin-nav a[href="/admin/scholarships"]').count()==1
        assert page.locator('.admin-nav a[data-nav="sources"]').count()==0
        page.screenshot(path=str(REPORTS/f'task14-responsive-{width}.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':844});page.locator('#menuToggle').click();page.keyboard.press('Escape')
    expect(page.locator('#menuToggle')).to_have_attribute('aria-expanded','false')


def test_database_bulk_import_duplicate_reject_and_inactive_preservation(page,live_app):
    """Direct database import skips duplicates and keeps inactive rows unpublished."""
    import json
    login(page,live_app,'admin');page.goto(live_app['base']+'/admin/scholarships')
    name='Browser Database Import '+secrets.token_hex(4)
    record={'name':name,'provider':'Synthetic software test provider',
            'description':'Synthetic browser test record only; never a real scholarship.',
            'award_amount':'Software test amount','eligible_courses':'Computer Science',
            'minimum_percentage':80,'source_url':'https://example.org/notices/import',
            'details_url':'https://example.org/scholarships/import','application_url':'https://example.org/apply/import',
            'active':False,'source_checked':False,'reuse_rights_confirmed':False}
    duplicate={**record}
    invalid={**record,'name':'Browser unsafe import record','details_url':'javascript:alert(1)'}
    file_payload={'name':'scholarships.json','mimeType':'application/json','buffer':json.dumps({'records':[record,duplicate,invalid]}).encode()}
    page.locator('#importForm input[type=file]').set_input_files(file_payload)
    page.get_by_role('button',name='Import rows').click()
    expect(page.locator('#importResult')).to_contain_text('Imported 1; duplicates 1; rejected 1.')
    base=live_app['base']
    assert page.request.get(base+'/api/scholarships?q='+name.replace(' ','+')).json()['items']==[]
    inactive=page.locator('#scholarshipRows article').filter(has_text=name)
    expect(inactive).to_be_visible()
    expect(inactive).to_contain_text('INACTIVE')
    page.screenshot(path=str(REPORTS/'task21-bulk-import.png'),full_page=True)


def test_database_management_ui_create_edit_filter_and_soft_delete(page,live_app):
    """The new admin database UI is exercised with isolated software-only data."""
    login(page, live_app, 'admin')
    page.get_by_role('link', name='Manage scholarships').click()
    expect(page.get_by_role('heading', name='Scholarship management')).to_be_visible()
    name = 'Browser Software Opportunity ' + secrets.token_hex(4)
    form = page.locator('#scholarshipForm')
    form.locator('[name="name"]').fill(name)
    form.locator('[name="provider"]').fill('Synthetic browser test provider')
    form.locator('[name="description"]').fill('Synthetic isolated browser data, not a real scholarship or a performance result.')
    form.locator('[name="award_amount"]').fill('Synthetic published amount field')
    form.locator('[name="eligible_courses"]').fill('Computer Science; Mathematics')
    form.locator('[name="minimum_percentage"]').fill('70')
    form.locator('[name="source_url"]').fill('https://example.org/notices/browser')
    form.locator('[name="active"]').check()
    form.locator('[name="details_url"]').fill('https://example.org/scholarships/browser')
    form.locator('[name="application_url"]').fill('https://example.org/apply/browser')
    form.locator('[name="source_checked"]').check()
    form.locator('[name="education_eligibility_checked"]').check()
    form.locator('[name="reuse_rights_confirmed"]').check()
    form.locator('[name="verification_note"]').fill('Synthetic offline source and reuse confirmation for the browser software test only.')
    form.get_by_role('button', name='Save scholarship').click()
    expect(page.locator('#status')).to_contain_text('published to the active database catalogue')
    assert page.request.get(live_app['base'] + '/api/scholarships?q=' + name.replace(' ', '+')).json()['items'][0]['active'] is True
    row = page.locator('#scholarshipRows article').filter(has_text=name)
    expect(row).to_be_visible()
    row.get_by_role('button', name='Edit').click()
    form.locator('[name="description"]').fill('Edited database entry verified through the existing admin UI.')
    form.locator('[name="source_checked"]').check()
    form.locator('[name="education_eligibility_checked"]').check()
    form.locator('[name="reuse_rights_confirmed"]').check()
    form.locator('[name="evidence_url"]').fill('https://example.org/scholarships/browser')
    form.locator('[name="verification_note"]').fill('Rechecked synthetic fixture page and reuse terms after a browser edit.')
    form.get_by_role('button', name='Save scholarship').click()
    expect(page.locator('#status')).to_contain_text('published to the active database catalogue')
    page.locator('#activeFilter').select_option('0')
    expect(page.locator('#scholarshipRows article').filter(has_text=name)).to_have_count(0)
    page.locator('#activeFilter').select_option('1')
    row = page.locator('#scholarshipRows article').filter(has_text=name)
    row.get_by_role('button', name='Deactivate').click()
    expect(page.locator('#scholarshipRows article').filter(has_text=name)).to_have_count(0)
    page.locator('#activeFilter').select_option('0')
    row = page.locator('#scholarshipRows article').filter(has_text=name)
    expect(row).to_be_visible()

    def fail_delete(route):
        route.fulfill(status=503, json={'error':'Synthetic delete failure response.'})
    # Match the record-specific endpoint without depending on a DOM data attribute.
    detail_id = page.request.get(live_app['base'] + '/api/admin/managed-scholarships', params={'q':name}).json()['items'][0]['id']
    delete_pattern=f'**/api/admin/managed-scholarships/{detail_id}'
    page.route(delete_pattern, fail_delete)
    page.once('dialog', lambda dialog: dialog.accept())
    with page.expect_response(lambda response: '/api/admin/managed-scholarships/' in response.url and response.request.method == 'DELETE') as deleted:
        row.get_by_role('button', name='Delete').click()
    assert deleted.value.status == 503
    expect(page.locator('#status')).to_contain_text('Synthetic delete failure response.')
    expect(page.locator('#scholarshipRows article').filter(has_text=name)).to_be_visible()
    page.unroute(delete_pattern, fail_delete)
    row = page.locator('#scholarshipRows article').filter(has_text=name)
    page.once('dialog', lambda dialog: dialog.accept())
    with page.expect_response(lambda response: response.url.endswith(f'/api/admin/managed-scholarships/{detail_id}') and response.request.method == 'DELETE') as deleted:
        row.get_by_role('button', name='Delete').click()
    assert deleted.value.json()['deleted'] is True
    expect(page.locator('#scholarshipRows article').filter(has_text=name)).to_have_count(0)
    assert page.request.get(live_app['base'] + '/api/admin/managed-scholarships', params={'q':name}).json()['items'] == []
    assert page.request.get(live_app['base'] + '/api/scholarships?q=' + name.replace(' ', '+')).json()['items'] == []
    page.reload()
    page.locator('#activeFilter').select_option('all')
    expect(page.locator('#scholarshipRows article').filter(has_text=name)).to_have_count(0)
    page.screenshot(path=str(REPORTS/'task21-database-management.png'), full_page=True)
