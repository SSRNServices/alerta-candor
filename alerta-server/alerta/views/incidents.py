from flask import current_app, g, jsonify, request
from flask_cors import cross_origin

from alerta.app import qb
from alerta.auth.decorators import permission
from alerta.exceptions import ApiError
from alerta.models.alert import Alert
from alerta.models.enums import Scope
from alerta.models.incident import Incident
from alerta.utils.audit import write_audit_trail
from alerta.utils.paging import Page
from alerta.utils.response import absolute_url, jsonp

from . import api


@api.route('/incident', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def create_incident():
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    try:
        incident = Incident.parse(request.json)
        alert_ids = request.json.get('alertIds') or []
        if alert_ids and not isinstance(alert_ids, list):
            raise ValueError('alertIds must be a list')
        note_text = request.json.get('note') or request.json.get('text')
        incident = incident.create(alert_ids=alert_ids, note_text=note_text)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-created',
        message=incident.title,
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=incident.id,
        type='incident',
        request=request,
    )

    return (
        jsonify(status='ok', id=incident.id, incident=incident.serialize),
        201,
        {'Location': absolute_url(f'/incident/{incident.id}')},
    )


@api.route('/incidents', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.read_incidents)
@jsonp
def list_incidents():
    query = qb.incidents.from_params(request.args)
    status_counts = Incident.get_counts_by_status(query)
    severity_counts = Incident.get_counts_by_severity(query)
    total = Incident.count(query)
    paging = Page.from_params(request.args, total)

    incidents = Incident.find_all(query, page=paging.page, page_size=paging.page_size)

    return jsonify(
        status='ok',
        page=paging.page,
        pageSize=paging.page_size,
        pages=paging.pages if total else 0,
        more=paging.has_more if total else False,
        incidents=[incident.serialize for incident in incidents],
        total=total,
        statusCounts=status_counts,
        severityCounts=severity_counts,
    )


@api.route('/incident/<incident_id>', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.read_incidents)
@jsonp
def get_incident(incident_id):
    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    alerts = incident.get_alerts()
    return jsonify(
        status='ok',
        total=1,
        incident=incident.serialize,
        alerts=[alert.serialize for alert in alerts],
    )


@api.route('/incident/<incident_id>', methods=['OPTIONS', 'PUT'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def update_incident(incident_id):
    if not request.json:
        raise ApiError('nothing to change', 400)

    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    allowed_fields = ('title', 'severity', 'status', 'assignee', 'tags', 'attributes')
    updates = {k: request.json[k] for k in allowed_fields if k in request.json}

    try:
        updated = incident.update(**updates)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-updated',
        message=updated.title,
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize)


@api.route('/incident/<incident_id>/action', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def action_incident(incident_id):
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    action = request.json.get('action')
    if not action:
        raise ApiError("must supply 'action' as json data", 400)

    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    text = request.json.get('text')
    timeout = request.json.get('timeout')
    close_alerts = bool(request.json.get('closeAlerts', True))
    sync_alerts = bool(request.json.get('syncAlerts', True))

    try:
        updated = incident.action(
            action=action,
            text=text,
            timeout=timeout,
            close_alerts=close_alerts,
            sync_alerts=sync_alerts,
        )
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event=f'incident-{action}',
        message=text or updated.title,
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize)


@api.route('/incident/<incident_id>/alerts', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def add_incident_alerts(incident_id):
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    alert_ids = request.json.get('alertIds')
    if not alert_ids or not isinstance(alert_ids, list):
        raise ApiError("must supply 'alertIds' as non-empty json list", 400)

    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    try:
        updated, count = incident.add_alerts(alert_ids)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-alerts-linked',
        message=f'Linked {count} alert(s)',
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize, linkedCount=count)


@api.route('/incident/<incident_id>/alerts/<alert_id>', methods=['OPTIONS', 'DELETE'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def remove_incident_alert(incident_id, alert_id):
    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    try:
        updated = incident.remove_alert(alert_id)
    except LookupError as e:
        raise ApiError(str(e), 404)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-alert-unlinked',
        message=f'Unlinked alert {alert_id}',
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize)


@api.route('/incident/<incident_id>/alerts/remove', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def remove_incident_alerts_bulk(incident_id):
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    alert_ids = request.json.get('alertIds')
    if not alert_ids or not isinstance(alert_ids, list):
        raise ApiError("must supply 'alertIds' as non-empty json list", 400)

    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    try:
        updated, count = incident.remove_alerts(alert_ids)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-alerts-unlinked',
        message=f'Removed {count} alert(s) from incident',
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize, removedCount=count)


@api.route('/incident/<incident_id>/note', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def add_incident_note(incident_id):
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    note_text = request.json.get('text') or request.json.get('note')
    if not note_text or not str(note_text).strip():
        raise ApiError("must supply 'text' for note", 400)

    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    try:
        note_entry, updated = incident.add_note(note_text)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-note-added',
        message=note_entry['text'],
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', note=note_entry, incident=updated.serialize), 201


@api.route('/incident/<incident_id>/note/<note_id>', methods=['OPTIONS', 'DELETE'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def delete_incident_note(incident_id, note_id):
    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    try:
        updated = incident.delete_note(note_id)
    except LookupError as e:
        raise ApiError(str(e), 404)
    except Exception as e:
        raise ApiError(str(e), 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-note-deleted',
        message=f'Note {note_id} removed',
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=updated.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok', incident=updated.serialize)


@api.route('/incident/<incident_id>', methods=['OPTIONS', 'DELETE'])
@cross_origin()
@permission(Scope.delete_incidents)
@jsonp
def delete_incident(incident_id):
    incident = Incident.find_by_id(incident_id)
    if not incident:
        raise ApiError('not found', 404)

    deleted = incident.delete()
    if not deleted:
        raise ApiError('failed to delete incident', 500)

    write_audit_trail.send(
        current_app._get_current_object(),
        event='incident-deleted',
        message=incident.title,
        user=g.login,
        customers=g.customers,
        scopes=g.scopes,
        resource_id=incident.id,
        type='incident',
        request=request,
    )

    return jsonify(status='ok')


@api.route('/alerts/incident', methods=['OPTIONS', 'PUT'])
@cross_origin()
@permission(Scope.write_incidents)
@jsonp
def bulk_assign_alerts_to_incident():
    if not request.json:
        raise ApiError('must supply JSON payload', 400)

    alert_ids = request.json.get('alertIds')
    if not alert_ids or not isinstance(alert_ids, list):
        raise ApiError("must supply 'alertIds' as non-empty json list", 400)

    incident_id = request.json.get('incidentId')
    if incident_id:
        incident = Incident.find_by_id(incident_id)
        if not incident:
            raise ApiError('incident not found', 404)
        updated, count = incident.add_alerts(alert_ids)
        return jsonify(status='ok', incident=updated.serialize, linkedCount=count)

    # Create a new incident on the fly from the selected alerts
    title = request.json.get('title')
    if not title or not str(title).strip():
        first_alert = Alert.find_by_id(alert_ids[0])
        if first_alert:
            title = f'{first_alert.resource}: {first_alert.text or first_alert.event}'
        else:
            raise ApiError("must supply 'incidentId' or 'title'", 400)

    severity = request.json.get('severity')
    if not severity:
        first_alert = Alert.find_by_id(alert_ids[0])
        severity = first_alert.severity if first_alert else 'major'

    try:
        incident = Incident(
            title=title,
            severity=severity,
            status=request.json.get('status') or 'open',
            assignee=request.json.get('assignee') or None,
            tags=request.json.get('tags') or [],
            attributes=request.json.get('attributes') or {},
        )
        note_text = request.json.get('note') or request.json.get('text')
        created = incident.create(alert_ids=alert_ids, note_text=note_text)
    except ValueError as e:
        raise ApiError(str(e), 400)
    except Exception as e:
        raise ApiError(str(e), 500)

    return jsonify(status='ok', incident=created.serialize, linkedCount=created.alert_count), 201
