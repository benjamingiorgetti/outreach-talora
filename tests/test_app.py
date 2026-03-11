from fastapi.testclient import TestClient

from talora_outreach.app import create_app
from talora_outreach.models import LeadRecord, LeadStatus
from talora_outreach.utils import isoformat, utc_now


def test_health(runtime):
    app = create_app(runtime)
    client = TestClient(app)
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json() == {
        'status': 'ok',
        'places_configured': True,
        'agentmail_configured': True,
        'webhook_configured': True,
    }


def test_webhook_updates_lead(runtime):
    runtime.sheets.append_leads([
        LeadRecord(
            lead_id='lead-1',
            created_at=isoformat(utc_now()),
            business_name='Salon Prisma',
            thread_id='thread-1',
            status=LeadStatus.SENT,
        )
    ])
    runtime.webhook_verifier.payload = {'type': 'message.bounced', 'bounce': {'thread_id': 'thread-1'}}
    app = create_app(runtime)
    client = TestClient(app)
    response = client.post('/webhooks/agentmail', content=b'{}', headers={'svix-id': '1', 'svix-timestamp': '1', 'svix-signature': 'sig'})
    assert response.status_code == 200
    updated = runtime.sheets.find_lead_by_id('lead-1')
    assert updated.status == LeadStatus.BOUNCED
