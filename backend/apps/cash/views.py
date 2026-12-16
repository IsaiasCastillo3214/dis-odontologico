"""Caja 1.0: cobros contra presupuestos aceptados, cierre de efectivo y anulación auditada.

No genera DTE/boletas, no valida acreditaciones bancarias, no calcula impuestos.
"""
from uuid import UUID
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import MembershipBranch
from apps.accounts.services import get_user_active_memberships
from apps.organizations.models import Branch
from apps.estimates.models import Estimate
from .models import CashPayment, CashSession

MAX_CLP = 2_000_000_000


def _uuid(value, field):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({field: 'Identificador UUID inválido.'}) from exc


def _money(value, field, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_CLP:
        raise ValidationError({field: f'Ingrese un entero CLP entre {minimum} y {MAX_CLP}.'})
    return value


def _text(value, field, limit=500, required=False):
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        raise ValidationError({field: f'Texto inválido (máximo {limit} caracteres).'})
    return value.strip()


def _keys(data, allowed):
    if not isinstance(data, dict):
        raise ValidationError({'detail': 'Se requiere un objeto JSON.'})
    extra = set(data) - set(allowed)
    if extra:
        raise ValidationError({'detail': 'Campos no admitidos: ' + ', '.join(sorted(extra))})


def _branch_access(request, branch_id=None, admin_only=False):
    branch = Branch.objects.select_related('organization').filter(pk=_uuid(
        branch_id if branch_id is not None else request.query_params.get('branch'), 'branch')).first()
    if branch is None or not branch.is_active or not branch.organization.is_active:
        raise NotFound('Sucursal no disponible.')
    user = request.user
    if user.is_superuser and user.is_active:
        return branch
    allowed_roles = ['ADMIN'] if admin_only else ['ADMIN', 'RECEPTION']
    members = get_user_active_memberships(user).filter(
        organization=branch.organization, roles__code__in=allowed_roles, roles__is_active=True,
    ).distinct()
    if not (members.filter(all_branches_access=True).exists() or MembershipBranch.objects.filter(
        membership__in=members, branch=branch,
    ).exists()):
        raise NotFound('Sucursal no disponible.')
    return branch


def _session_data(obj):
    return {
        'id': str(obj.pk), 'branch': str(obj.branch_id), 'status': obj.status,
        'opening_cash_clp': obj.opening_cash_clp, 'expected_cash_clp': obj.expected_cash_clp,
        'declared_cash_clp': obj.declared_cash_clp,
        'opened_by': obj.opened_by.username, 'opened_at': obj.opened_at.isoformat(),
        'closed_at': obj.closed_at.isoformat() if obj.closed_at else None,
        'closing_note': obj.closing_note,
    }


def _payment_data(obj):
    return {
        'id': str(obj.pk), 'session_id': str(obj.session_id),
        'estimate_id': str(obj.estimate_id), 'estimate_number': obj.estimate.number,
        'patient_id': str(obj.estimate.patient_id),
        'amount_clp': obj.amount_clp, 'method': obj.method, 'reference': obj.reference,
        'note': obj.note, 'status': obj.status,
        'registered_by': obj.registered_by.username, 'registered_at': obj.registered_at.isoformat(),
        'voided_at': obj.voided_at.isoformat() if obj.voided_at else None,
        'void_reason': obj.void_reason,
    }


def _paid(est):
    return CashPayment.objects.filter(estimate=est, status='ACTIVE').aggregate(total=Sum('amount_clp'))['total'] or 0


def _open(branch, lock=False):
    qs = CashSession.objects
    if lock:
        qs = qs.select_for_update()
    return qs.filter(branch=branch, status='OPEN').first()


def _session_summary(session):
    payments = CashPayment.objects.filter(session=session, status='ACTIVE')
    amounts = {key: payments.filter(method=key).aggregate(total=Sum('amount_clp'))['total'] or 0
               for key in ['CASH', 'TRANSFER', 'CARD']}
    return {'cash_clp': amounts['CASH'], 'transfer_clp': amounts['TRANSFER'],
            'card_clp': amounts['CARD'], 'total_clp': sum(amounts.values()),
            'expected_cash_clp': session.opening_cash_clp + amounts['CASH']}


class CashBase(APIView):
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response


class CashOverviewView(CashBase):
    def get(self, request):
        branch = _branch_access(request)
        open_session = _open(branch)
        sessions = list(CashSession.objects.filter(branch=branch).select_related('opened_by')[:30])
        payments = list(CashPayment.objects.filter(branch=branch).select_related(
            'estimate', 'registered_by').order_by('-registered_at')[:100])
        estimates = (Estimate.objects.filter(branch=branch, status='ACCEPTED')
                     .select_related('patient').order_by('-created_at')[:150])
        receivables = []
        for est in estimates:
            paid = _paid(est)
            receivables.append({'id': str(est.pk), 'number': est.number,
                'patient_id': str(est.patient_id), 'patient_name': est.patient.full_name,
                'total_clp': est.total, 'paid_clp': paid,
                'balance_clp': max(0, est.total - paid)})
        return Response({
            'branch': str(branch.pk),
            'open_session': _session_data(open_session) if open_session else None,
            'summary': _session_summary(open_session) if open_session else None,
            'sessions': [_session_data(s) for s in sessions],
            'payments': [_payment_data(p) for p in payments],
            'receivables': receivables,
            'can_manage_sessions': bool(request.user.is_superuser or
                get_user_active_memberships(request.user).filter(
                    organization=branch.organization, roles__code='ADMIN', roles__is_active=True,
                ).exists()),
        })


class CashSessionsView(CashBase):
    def post(self, request):
        _keys(request.data, {'branch', 'opening_cash_clp', 'opening_note'})
        branch = _branch_access(request, request.data.get('branch'), admin_only=True)
        opening = _money(request.data.get('opening_cash_clp'), 'opening_cash_clp')
        note = _text(request.data.get('opening_note', ''), 'opening_note', 300)
        try:
            with transaction.atomic():
                Branch.objects.select_for_update().get(pk=branch.pk)
                if _open(branch):
                    raise ValidationError({'session': 'Ya existe una caja abierta en esta sucursal.'})
                session = CashSession.objects.create(branch=branch, opened_by=request.user,
                    opening_cash_clp=opening, opening_note=note)
                return Response(_session_data(session), status=201)
        except IntegrityError as exc:
            raise ValidationError({'session': 'Ya existe una caja abierta.'}) from exc


class CashCloseView(CashBase):
    def post(self, request, session_id):
        _keys(request.data, {'branch', 'declared_cash_clp', 'closing_note'})
        branch = _branch_access(request, request.data.get('branch'), admin_only=True)
        declared = _money(request.data.get('declared_cash_clp'), 'declared_cash_clp')
        note = _text(request.data.get('closing_note', ''), 'closing_note', 500)
        with transaction.atomic():
            Branch.objects.select_for_update().get(pk=branch.pk)
            session = CashSession.objects.select_for_update().filter(pk=session_id, branch=branch).first()
            if session is None:
                raise NotFound('Caja no disponible.')
            if session.status != 'OPEN':
                raise ValidationError({'session': 'La caja ya está cerrada.'})
            summary = _session_summary(session)
            session.expected_cash_clp = summary['expected_cash_clp']
            session.declared_cash_clp = declared
            session.closing_note = note
            session.status = 'CLOSED'
            session.closed_by = request.user
            session.closed_at = timezone.now()
            session.save(update_fields=['expected_cash_clp', 'declared_cash_clp', 'closing_note',
                                        'status', 'closed_by', 'closed_at'])
            return Response({'session': _session_data(session),
                             'difference_cash_clp': declared - summary['expected_cash_clp'],
                             'summary': summary})


class CashPaymentsView(CashBase):
    def post(self, request):
        _keys(request.data, {'branch', 'estimate_id', 'amount_clp', 'method', 'reference', 'note', 'client_token'})
        branch = _branch_access(request, request.data.get('branch'))
        est_id = _uuid(request.data.get('estimate_id'), 'estimate_id')
        token = _uuid(request.data.get('client_token'), 'client_token')
        amount = _money(request.data.get('amount_clp'), 'amount_clp', 1)
        method = request.data.get('method')
        if method not in ('CASH', 'TRANSFER', 'CARD'):
            raise ValidationError({'method': 'Seleccione un medio de pago válido.'})
        reference = _text(request.data.get('reference', ''), 'reference', 100, method != 'CASH')
        note = _text(request.data.get('note', ''), 'note', 500)
        with transaction.atomic():
            # Lock de sucursal serializa apertura/cierre y cobros de una caja.
            Branch.objects.select_for_update().get(pk=branch.pk)
            session = _open(branch, lock=True)
            if session is None:
                raise ValidationError({'session': 'Abra la caja antes de registrar cobros.'})
            duplicate = CashPayment.objects.filter(client_token=token).first()
            if duplicate:
                if (duplicate.branch_id != branch.pk or duplicate.estimate_id != est_id or
                    duplicate.amount_clp != amount or duplicate.method != method or
                    duplicate.reference != reference):
                    raise ValidationError({'client_token': 'Identificador reutilizado con otros datos.'})
                return Response(_payment_data(duplicate))
            estimate = Estimate.objects.select_for_update().filter(pk=est_id, branch=branch).first()
            if estimate is None:
                raise NotFound('Presupuesto no disponible.')
            if estimate.status != 'ACCEPTED':
                raise ValidationError({'estimate_id': 'Solo se cobran presupuestos aceptados.'})
            balance = estimate.total - _paid(estimate)
            if amount > balance:
                raise ValidationError({'amount_clp': f'El abono supera el saldo pendiente ({balance} CLP).'})
            payment = CashPayment.objects.create(branch=branch, session=session, estimate=estimate,
                amount_clp=amount, method=method, reference=reference, note=note,
                client_token=token, registered_by=request.user)
            return Response(_payment_data(payment), status=201)


class CashVoidView(CashBase):
    def post(self, request, payment_id):
        _keys(request.data, {'branch', 'reason'})
        branch = _branch_access(request, request.data.get('branch'), admin_only=True)
        reason = _text(request.data.get('reason', ''), 'reason', 500, required=True)
        with transaction.atomic():
            Branch.objects.select_for_update().get(pk=branch.pk)
            session = CashSession.objects.select_for_update().filter(branch=branch, status='OPEN').first()
            payment = (CashPayment.objects.select_for_update().select_related('session', 'estimate')
                       .filter(pk=payment_id, branch=branch).first())
            if payment is None:
                raise NotFound('Pago no disponible.')
            if payment.status != 'ACTIVE':
                raise ValidationError({'payment': 'El pago ya fue anulado.'})
            if session is None or payment.session_id != session.pk:
                raise ValidationError({'payment': 'No se pueden anular pagos de cajas cerradas.'})
            payment.status = 'VOIDED'
            payment.voided_by = request.user
            payment.voided_at = timezone.now()
            payment.void_reason = reason
            payment.save(update_fields=['status', 'voided_by', 'voided_at', 'void_reason'])
            return Response(_payment_data(payment))
