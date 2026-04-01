from talora_outreach.clients.sheets import GoogleSheetsClient
from talora_outreach.models import BOOKING_COLUMNS, LEAD_COLUMNS, MESSAGE_COLUMNS, THREAD_COLUMNS, BookingRecord, LeadRecord, MessageRecord, ThreadRecord


class _Request:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload()


class FakeSheetsService:
    def __init__(self):
        self.sheet_names = set()
        self.values_map: dict[str, list[list[str]]] = {}

    def spreadsheets(self):
        return self

    def get(self, spreadsheetId=None, fields=None):
        return _Request(lambda: {"sheets": [{"properties": {"title": name}} for name in sorted(self.sheet_names)]})

    def batchUpdate(self, spreadsheetId=None, body=None):
        def _execute():
            for request in body.get("requests", []):
                name = request["addSheet"]["properties"]["title"]
                self.sheet_names.add(name)
            return {}

        return _Request(_execute)

    def values(self):
        return self

    def get(self, spreadsheetId=None, range=None):  # type: ignore[override]
        return _Request(lambda: {"values": self.values_map.get(range, [])})

    def update(self, spreadsheetId=None, range=None, valueInputOption=None, body=None):
        def _execute():
            self.values_map[range] = body["values"]
            return {}

        return _Request(_execute)

    def append(self, spreadsheetId=None, range=None, valueInputOption=None, insertDataOption=None, body=None):
        def _execute():
            self.values_map.setdefault(range, [])
            self.values_map[range].extend(body["values"])
            return {}

        return _Request(_execute)


class FakeSpreadsheetRoot:
    def __init__(self):
        self.sheet_names = set()
        self.values_map: dict[str, list[list[str]]] = {}

    def spreadsheets(self):
        return FakeSpreadsheetFacade(self)


class FakeSpreadsheetFacade:
    def __init__(self, root):
        self.root = root

    def get(self, spreadsheetId=None, fields=None):
        return _Request(lambda: {"sheets": [{"properties": {"title": name}} for name in sorted(self.root.sheet_names)]})

    def batchUpdate(self, spreadsheetId=None, body=None):
        def _execute():
            for request in body.get("requests", []):
                name = request["addSheet"]["properties"]["title"]
                self.root.sheet_names.add(name)
            return {}

        return _Request(_execute)

    def values(self):
        return FakeValuesFacade(self.root)


class FakeValuesFacade:
    def __init__(self, root):
        self.root = root

    def get(self, spreadsheetId=None, range=None):
        return _Request(lambda: {"values": self.root.values_map.get(range, [])})

    def update(self, spreadsheetId=None, range=None, valueInputOption=None, body=None):
        def _execute():
            self.root.values_map[range] = body["values"]
            return {}

        return _Request(_execute)

    def append(self, spreadsheetId=None, range=None, valueInputOption=None, insertDataOption=None, body=None):
        def _execute():
            self.root.values_map.setdefault(range, [])
            self.root.values_map[range].extend(body["values"])
            return {}

        return _Request(_execute)


def test_ensure_schema_writes_all_headers():
    service = FakeSpreadsheetRoot()
    client = GoogleSheetsClient(spreadsheet_id="sheet-id", service_account_info={}, service=service)
    client.ensure_schema()
    assert "Leads!1:1" in service.values_map
    assert service.values_map["Leads!1:1"][0] == LEAD_COLUMNS
    assert service.values_map["Threads!1:1"][0] == THREAD_COLUMNS
    assert service.values_map["Messages!1:1"][0] == MESSAGE_COLUMNS
    assert service.values_map["Bookings!1:1"][0] == BOOKING_COLUMNS


def test_row_serialization_keeps_new_fields():
    lead = LeadRecord(lead_id="lead-1", reply_confidence="0.85", booking_status="slots_proposed")
    thread = ThreadRecord(thread_id="thread-1", booking_attempt_token="token-1")
    message = MessageRecord(message_id="msg-1", raw_text="Hola", normalized_text="hola")
    booking = BookingRecord(booking_id="booking-1", proposed_slots_json="[]", booking_attempt_token="token-1")
    assert lead.to_sheet_dict()["reply_confidence"] == "0.85"
    assert thread.to_sheet_dict()["booking_attempt_token"] == "token-1"
    assert message.to_sheet_dict()["raw_text"] == "Hola"
    assert booking.to_sheet_dict()["booking_attempt_token"] == "token-1"
