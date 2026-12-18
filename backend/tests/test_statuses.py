from app.ext.statuses import ExtStatus
from app.statuses import (
    CLAIMABLE_STATUSES,
    RECLAIMABLE_STATUSES,
    RESENDABLE_STATUSES,
    RESEND_STUCK_STATUSES,
    RESETTABLE_STATUSES,
    TERMINAL_ERROR_STATUSES,
    Status,
    is_resendable,
    is_resettable,
)


def test_claimable_contains_new_and_repreparing():
    assert Status.NEW in CLAIMABLE_STATUSES
    assert Status.REPREPARING in CLAIMABLE_STATUSES


def test_is_resendable():
    assert is_resendable(Status.PREPARE_ERROR) is True
    assert is_resendable(Status.NEW) is False


def test_resendable_exactly_seven():
    assert len(RESENDABLE_STATUSES) == 7
    assert Status.PREPARE_ERROR in RESENDABLE_STATUSES
    assert Status.TRANSFORM_ERROR in RESENDABLE_STATUSES
    assert Status.SPUTNIK_VALIDATION_ERROR in RESENDABLE_STATUSES
    assert Status.SPUTNIK_TRANSFER_ERROR in RESENDABLE_STATUSES
    # ext-ошибки тоже переотправляемы (из кабинета, через основной путь)
    assert ExtStatus.VALIDATION_ERROR in RESENDABLE_STATUSES
    assert ExtStatus.DUPLICATE in RESENDABLE_STATUSES
    assert ExtStatus.TRANSFER_ERROR in RESENDABLE_STATUSES


def test_resettable_exactly_three_in_progress():
    assert len(RESETTABLE_STATUSES) == 3
    assert Status.PREPARING in RESETTABLE_STATUSES
    assert Status.TRANSFORMING in RESETTABLE_STATUSES
    assert Status.SENDING in RESETTABLE_STATUSES


def test_is_resettable():
    assert is_resettable(Status.PREPARING) is True
    assert is_resettable(Status.TRANSFORMING) is True
    assert is_resettable(Status.SENDING) is True
    assert is_resettable(Status.NEW) is False
    assert is_resettable(Status.PREPARE_ERROR) is False


def test_resettable_equals_reclaimable():
    assert set(RESETTABLE_STATUSES) == set(RECLAIMABLE_STATUSES)


def test_resend_stuck_union_of_terminal_and_in_progress():
    expected = set(TERMINAL_ERROR_STATUSES) | set(RESETTABLE_STATUSES)
    assert set(RESEND_STUCK_STATUSES) == expected
    assert Status.PREPARE_ERROR in RESEND_STUCK_STATUSES
    assert Status.SENDING in RESEND_STUCK_STATUSES
    assert Status.NEW not in RESEND_STUCK_STATUSES
    assert Status.CREATED not in RESEND_STUCK_STATUSES
    assert Status.SPUTNIK_DUPLICATE not in RESEND_STUCK_STATUSES
