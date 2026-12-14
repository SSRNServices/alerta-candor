from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID, uuid4

from flask import g

from alerta.app import db
from alerta.database.base import Query
from alerta.models.alert import Alert
from alerta.utils.format import DateTime
from alerta.utils.response import absolute_url

JSON = Dict[str, Any]

VALID_INCIDENT_SEVERITIES = (
    'critical',
    'major',
    'minor',
    'warning',
    'indeterminate',
    'cleared',
    'normal',
    'ok',
)
VALID_INCIDENT_STATUSES = ('open', 'ack', 'shelved', 'closed')


def is_valid_uuid(val: str) -> bool:
    if not val or not isinstance(val, str):
        return False
    try:
        UUID(val)
        return True
    except (ValueError, TypeError):
        return False


class Incident:
    """First-class Incident model for grouping related Alerta alerts."""

    def __init__(self, title: str, **kwargs) -> None:
        if not title or not str(title).strip():
            raise ValueError('Missing mandatory value for "title"')

        severity = (kwargs.get('severity') or 'indeterminate').lower()
        if severity not in VALID_INCIDENT_SEVERITIES:
            raise ValueError(f'Invalid severity "{severity}"')

        status = (kwargs.get('status') or 'open').lower()
        if status not in VALID_INCIDENT_STATUSES:
            raise ValueError(f'Invalid status "{status}"')

        tags = kwargs.get('tags') or []
        if not isinstance(tags, list):
            raise ValueError('tags must be a list')

        attributes = kwargs.get('attributes') or {}
        if not isinstance(attributes, dict):
            raise ValueError('attributes must be a JSON object')

        now = datetime.utcnow()
        raw_id = kwargs.get('id')
        if raw_id is not None and not is_valid_uuid(str(raw_id)):
            raise ValueError('id must be a valid UUID')

        self.id = str(raw_id) if raw_id else str(uuid4())
        raw_code = kwargs.get('incident_code')
        self.incident_code = str(raw_code).strip().lower() if raw_code else self.id.replace('-', '')[:8].lower()
        self.title = str(title).strip()
        self.severity = severity
        self.status = status
        self.assignee = kwargs.get('assignee') or None
        self.tags = [str(t) for t in tags if str(t).strip()]
        self.attributes = attributes
        self.create_time = kwargs.get('create_time') or now
        self.update_time = kwargs.get('update_time') or self.create_time
        self.last_receive_time = kwargs.get('last_receive_time') or self.create_time
        self.history = kwargs.get('history') or []
        self.notes = kwargs.get('notes') or []
        self.alert_count = int(kwargs.get('alert_count', 0) or 0)

    @property
    def duration(self) -> int:
        if not self.create_time:
            return 0
        elapsed = (datetime.utcnow() - self.create_time).total_seconds()
        return max(0, int(elapsed))

    @classmethod
    def parse(cls, json: JSON) -> 'Incident':
        if not isinstance(json, dict):
            raise ValueError('Invalid JSON payload')
        return Incident(
            id=json.get('id'),
            incident_code=json.get('incidentCode'),
            title=json.get('title'),
            severity=json.get('severity') or 'indeterminate',
            status=json.get('status') or 'open',
            assignee=json.get('assignee') or None,
            tags=json.get('tags') or [],
            attributes=json.get('attributes') or {},
        )

    @property
    def serialize(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'incidentCode': self.incident_code,
            'href': absolute_url('/incident/' + self.id),
            'title': self.title,
            'severity': self.severity,
            'status': self.status,
            'assignee': self.assignee,
            'tags': self.tags,
            'attributes': self.attributes,
            'createTime': self.create_time,
            'updateTime': self.update_time,
            'lastReceiveTime': self.last_receive_time,
            'duration': self.duration,
            'alertCount': self.alert_count,
            'history': self.history,
            'notes': self.notes,
        }

    def __repr__(self) -> str:
        return (
            f'Incident(id={self.id!r}, title={self.title!r}, severity={self.severity!r}, '
            f'status={self.status!r}, assignee={self.assignee!r})'
        )

    @classmethod
    def from_document(cls, doc: Dict[str, Any]) -> Optional['Incident']:
        if not doc:
            return None
        return Incident(
            id=doc.get('id') or doc.get('_id'),
            incident_code=doc.get('incidentCode'),
            title=doc.get('title'),
            severity=doc.get('severity', 'indeterminate'),
            status=doc.get('status', 'open'),
            assignee=doc.get('assignee'),
            tags=doc.get('tags') or [],
            attributes=doc.get('attributes') or {},
            create_time=doc.get('createTime'),
            update_time=doc.get('updateTime'),
            last_receive_time=doc.get('lastReceiveTime'),
            history=doc.get('history') or [],
            notes=doc.get('notes') or [],
            alert_count=doc.get('alertCount', 0),
        )

    @classmethod
    def from_record(cls, rec) -> Optional['Incident']:
        if not rec:
            return None
        return Incident(
            id=str(rec.id),
            incident_code=getattr(rec, 'incident_code', None),
            title=rec.title,
            severity=rec.severity,
            status=rec.status,
            assignee=rec.assignee,
            tags=list(rec.tags or []),
            attributes=dict(rec.attributes or {}),
            create_time=rec.create_time,
            update_time=rec.update_time,
            last_receive_time=rec.last_receive_time,
            history=list(rec.history or []),
            notes=list(rec.notes or []),
            alert_count=getattr(rec, 'alert_count', 0) or 0,
        )

    @classmethod
    def from_db(cls, r: Union[Dict, Tuple, None]) -> Optional['Incident']:
        if r is None:
            return None
        if isinstance(r, dict):
            return cls.from_document(r)
        return cls.from_record(r)

    @staticmethod
    def _actor(user: Optional[str] = None) -> str:
        return user or getattr(g, 'login', None) or 'system'

    def create(
        self,
        alert_ids: Optional[List[str]] = None,
        note_text: Optional[str] = None,
        user: Optional[str] = None,
    ) -> 'Incident':
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        self.create_time = now
        self.update_time = now
        self.last_receive_time = now
        self.history = [
            {
                'id': str(uuid4()),
                'type': 'new',
                'status': self.status,
                'severity': self.severity,
                'assignee': self.assignee,
                'text': f'Incident created: {self.title}',
                'user': actor,
                'updateTime': now_iso,
            }
        ]
        if note_text and str(note_text).strip():
            self.notes = [
                {
                    'id': str(uuid4()),
                    'text': str(note_text).strip(),
                    'user': actor,
                    'createTime': now_iso,
                }
            ]
        created = Incident.from_db(db.create_incident(self))
        if alert_ids:
            created, _ = created.add_alerts(alert_ids, user=actor)
        return created

    @staticmethod
    def find_by_id(id: str) -> Optional['Incident']:
        if not is_valid_uuid(id):
            return None
        return Incident.from_db(db.get_incident(id))

    @staticmethod
    def find_all(query: Query = None, page: int = 1, page_size: int = 50) -> List['Incident']:
        return [Incident.from_db(rec) for rec in db.get_incidents(query, page, page_size)]

    @staticmethod
    def count(query: Query = None) -> int:
        return db.get_incidents_count(query)

    @staticmethod
    def get_counts_by_status(query: Query = None) -> Dict[str, int]:
        return db.get_incidents_counts_by_status(query)

    @staticmethod
    def get_counts_by_severity(query: Query = None) -> Dict[str, int]:
        return db.get_incidents_counts_by_severity(query)

    def update(self, user: Optional[str] = None, **kwargs) -> 'Incident':
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        history_entries = []
        fields = {}

        if 'title' in kwargs and kwargs['title'] is not None:
            new_title = str(kwargs['title']).strip()
            if not new_title:
                raise ValueError('title must not be empty')
            if new_title != self.title:
                fields['title'] = new_title
                history_entries.append({
                    'id': str(uuid4()),
                    'type': 'update',
                    'status': self.status,
                    'severity': self.severity,
                    'assignee': self.assignee,
                    'text': f'Title updated to "{new_title}"',
                    'user': actor,
                    'updateTime': now_iso,
                })

        if 'severity' in kwargs and kwargs['severity'] is not None:
            new_sev = str(kwargs['severity']).lower()
            if new_sev not in VALID_INCIDENT_SEVERITIES:
                raise ValueError(f'Invalid severity "{new_sev}"')
            if new_sev != self.severity:
                fields['severity'] = new_sev
                history_entries.append({
                    'id': str(uuid4()),
                    'type': 'severity',
                    'status': kwargs.get('status', self.status),
                    'severity': new_sev,
                    'assignee': self.assignee,
                    'text': f'Severity changed from {self.severity} to {new_sev}',
                    'user': actor,
                    'updateTime': now_iso,
                })

        if 'status' in kwargs and kwargs['status'] is not None:
            new_status = str(kwargs['status']).lower()
            if new_status not in VALID_INCIDENT_STATUSES:
                raise ValueError(f'Invalid status "{new_status}"')
            if new_status != self.status:
                fields['status'] = new_status
                history_entries.append({
                    'id': str(uuid4()),
                    'type': 'status',
                    'status': new_status,
                    'severity': fields.get('severity', self.severity),
                    'assignee': self.assignee,
                    'text': f'Status changed from {self.status} to {new_status}',
                    'user': actor,
                    'updateTime': now_iso,
                })

        if 'assignee' in kwargs:
            new_assignee = kwargs['assignee'] or None
            if new_assignee != self.assignee:
                fields['assignee'] = new_assignee
                history_entries.append({
                    'id': str(uuid4()),
                    'type': 'assign',
                    'status': fields.get('status', self.status),
                    'severity': fields.get('severity', self.severity),
                    'assignee': new_assignee,
                    'text': f'Assignee changed to {new_assignee or "unassigned"}',
                    'user': actor,
                    'updateTime': now_iso,
                })

        if 'tags' in kwargs and kwargs['tags'] is not None:
            if not isinstance(kwargs['tags'], list):
                raise ValueError('tags must be a list')
            new_tags = [str(t) for t in kwargs['tags'] if str(t).strip()]
            if new_tags != self.tags:
                fields['tags'] = new_tags
                history_entries.append({
                    'id': str(uuid4()),
                    'type': 'tags',
                    'status': fields.get('status', self.status),
                    'severity': fields.get('severity', self.severity),
                    'assignee': fields.get('assignee', self.assignee),
                    'text': 'Tags updated',
                    'user': actor,
                    'updateTime': now_iso,
                })

        if 'attributes' in kwargs and kwargs['attributes'] is not None:
            if not isinstance(kwargs['attributes'], dict):
                raise ValueError('attributes must be a JSON object')
            fields['attributes'] = kwargs['attributes']
            history_entries.append({
                'id': str(uuid4()),
                'type': 'attributes',
                'status': fields.get('status', self.status),
                'severity': fields.get('severity', self.severity),
                'assignee': fields.get('assignee', self.assignee),
                'text': 'Attributes updated',
                'user': actor,
                'updateTime': now_iso,
            })

        if not history_entries:
            history_entries.append({
                'id': str(uuid4()),
                'type': 'update',
                'status': self.status,
                'severity': self.severity,
                'assignee': self.assignee,
                'text': 'Incident updated',
                'user': actor,
                'updateTime': now_iso,
            })

        return Incident.from_db(
            db.update_incident(
                self.id,
                fields=fields,
                update_time=now,
                history_entry=history_entries,
            )
        )

    def action(
        self,
        action: str,
        text: Optional[str] = None,
        timeout: Optional[int] = None,
        close_alerts: bool = True,
        sync_alerts: bool = True,
        user: Optional[str] = None,
    ) -> 'Incident':
        action_norm = (action or '').lower().strip()
        action_to_status = {
            'open': 'open',
            'ack': 'ack',
            'unack': 'open',
            'shelve': 'shelved',
            'unshelve': 'open',
            'close': 'closed',
        }
        if action_norm not in action_to_status:
            raise ValueError(
                f'Invalid incident action "{action}" (must be open, ack, unack, shelve, unshelve, or close)'
            )

        new_status = action_to_status[action_norm]
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        shelve_timeout = int(timeout) if timeout is not None else 7200
        action_text = (text or '').strip()
        if not action_text:
            if action_norm == 'shelve':
                action_text = f'Incident shelved for {shelve_timeout}s by {actor}'
            else:
                action_text = f'Incident {action_norm} by {actor}'

        fields: Dict[str, Any] = {'status': new_status}
        new_severity = self.severity
        if action_norm == 'close':
            new_severity = 'normal'
            fields['severity'] = 'normal'

        history_entry = {
            'id': str(uuid4()),
            'type': action_norm,
            'status': new_status,
            'severity': new_severity,
            'assignee': self.assignee,
            'text': action_text,
            'user': actor,
            'updateTime': now_iso,
        }

        updated = Incident.from_db(
            db.update_incident(
                self.id,
                fields=fields,
                update_time=now,
                history_entry=history_entry,
            )
        )

        linked_alerts = self.get_alerts()
        if action_norm == 'close' and close_alerts:
            for alert in linked_alerts:
                if alert.status != 'closed':
                    try:
                        alert.from_action('close', text=f'Closed via incident {self.incident_code or self.title}')
                    except Exception:
                        alert.set_status('closed', text=f'Closed via incident {self.incident_code or self.title}')
        elif sync_alerts:
            if action_norm == 'ack':
                for alert in linked_alerts:
                    if alert.status == 'open':
                        try:
                            alert.from_action('ack', text=f'Acked via incident {self.incident_code or self.title}')
                        except Exception:
                            alert.set_status('ack', text=f'Acked via incident {self.incident_code or self.title}')
            elif action_norm == 'unack':
                for alert in linked_alerts:
                    if alert.status == 'ack':
                        try:
                            alert.from_action('unack', text=f'Unacked via incident {self.incident_code or self.title}')
                        except Exception:
                            alert.set_status('open', text=f'Unacked via incident {self.incident_code or self.title}')
            elif action_norm == 'shelve':
                for alert in linked_alerts:
                    if alert.status in ('open', 'ack'):
                        try:
                            alert.from_action('shelve', text=f'Shelved via incident {self.incident_code or self.title}', timeout=shelve_timeout)
                        except Exception:
                            alert.set_status('shelved', text=f'Shelved via incident {self.incident_code or self.title}', timeout=shelve_timeout)
            elif action_norm == 'unshelve':
                for alert in linked_alerts:
                    if alert.status == 'shelved':
                        try:
                            alert.from_action('unshelve', text=f'Unshelved via incident {self.incident_code or self.title}')
                        except Exception:
                            alert.set_status('open', text=f'Unshelved via incident {self.incident_code or self.title}')

        return Incident.find_by_id(self.id)

    def add_alerts(self, alert_ids: List[str], user: Optional[str] = None) -> Tuple['Incident', int]:
        if not isinstance(alert_ids, list) or not alert_ids:
            raise ValueError('alertIds must be a non-empty list')
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        linked_ids = db.link_alerts_to_incident(self.id, self.title, alert_ids, incident_code=self.incident_code)
        latest_alert_time = db.get_incident_latest_alert_time(self.id) or now
        history_entry = {
            'id': str(uuid4()),
            'type': 'alerts_linked',
            'status': self.status,
            'severity': self.severity,
            'text': f'Added {len(linked_ids)} alert(s) to incident',
            'user': actor,
            'updateTime': now_iso,
        }
        updated = Incident.from_db(
            db.update_incident(
                self.id,
                fields={'last_receive_time': latest_alert_time},
                update_time=now,
                history_entry=history_entry,
            )
        )
        return updated, len(linked_ids)

    def remove_alert(self, alert_id: str, user: Optional[str] = None) -> 'Incident':
        updated, count = self.remove_alerts([alert_id], user=user)
        if count == 0:
            raise LookupError('Alert is not linked to this incident')
        return updated

    def remove_alerts(self, alert_ids: List[str], user: Optional[str] = None) -> Tuple['Incident', int]:
        if not isinstance(alert_ids, list) or not alert_ids:
            raise ValueError('alertIds must be a non-empty list')
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        removed_ids = db.unlink_alerts_from_incident(self.id, alert_ids)
        if not removed_ids:
            return self, 0
        latest_alert_time = db.get_incident_latest_alert_time(self.id) or self.create_time or now
        history_entry = {
            'id': str(uuid4()),
            'type': 'alert_unlinked',
            'status': self.status,
            'severity': self.severity,
            'text': f'Removed {len(removed_ids)} alert(s) from incident',
            'user': actor,
            'updateTime': now_iso,
        }
        updated = Incident.from_db(
            db.update_incident(
                self.id,
                fields={'last_receive_time': latest_alert_time},
                update_time=now,
                history_entry=history_entry,
            )
        )
        return updated, len(removed_ids)

    def get_alerts(self) -> List[Alert]:
        return [Alert.from_db(rec) for rec in db.get_incident_alerts(self.id)]

    def add_note(self, text: str, user: Optional[str] = None) -> Tuple[Dict[str, Any], 'Incident']:
        if not text or not str(text).strip():
            raise ValueError('Note text is required')
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        note_entry = {
            'id': str(uuid4()),
            'text': str(text).strip(),
            'user': actor,
            'createTime': now_iso,
        }
        history_entry = {
            'id': str(uuid4()),
            'type': 'note',
            'status': self.status,
            'severity': self.severity,
            'text': str(text).strip(),
            'user': actor,
            'updateTime': now_iso,
        }
        updated = Incident.from_db(
            db.add_incident_note(
                self.id,
                note_entry=note_entry,
                history_entry=history_entry,
                update_time=now,
            )
        )
        return note_entry, updated

    def delete_note(self, note_id: str, user: Optional[str] = None) -> 'Incident':
        existing = [n for n in (self.notes or []) if n.get('id') == note_id]
        if not existing:
            raise LookupError('Note not found')
        remaining_notes = [n for n in (self.notes or []) if n.get('id') != note_id]
        actor = self._actor(user)
        now = datetime.utcnow()
        now_iso = DateTime.iso8601(now)
        history_entry = {
            'id': str(uuid4()),
            'type': 'dismiss',
            'status': self.status,
            'severity': self.severity,
            'text': f'Note removed: {existing[0].get("text", "")}',
            'user': actor,
            'updateTime': now_iso,
        }
        return Incident.from_db(
            db.replace_incident_notes(
                self.id,
                notes=remaining_notes,
                history_entry=history_entry,
                update_time=now,
            )
        )

    def delete(self) -> bool:
        return bool(db.delete_incident(self.id))
