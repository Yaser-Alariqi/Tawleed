from core.verification_status import overall_verification_status


def test_fully_verified_when_sqlite_and_supported_business_rules_pass():
    assert overall_verification_status("SUCCESS", [], []) == "SUCCESS"


def test_unsupported_rules_make_report_partial_not_success():
    assert overall_verification_status("SUCCESS", [], ["قاعدة غير مدعومة"]) == "PARTIALLY_VERIFIED"


def test_business_rule_issue_overrides_sqlite_success():
    assert overall_verification_status("SUCCESS", [{"message": "invalid"}], []) == "UNEXPECTED_FAILURE"


def test_sqlite_failure_overrides_unsupported_status():
    assert overall_verification_status("UNEXPECTED_FAILURE", [], ["unsupported"]) == "UNEXPECTED_FAILURE"


def test_missing_sqlite_validation_does_not_claim_success():
    assert overall_verification_status("UNKNOWN", [], []) == "NOT_VERIFIED"


def test_disabling_available_business_rules_marks_result_partial():
    assert overall_verification_status(
        "SUCCESS", [], [], business_rules_available=True, business_rules_enabled=False
    ) == "PARTIALLY_VERIFIED"


def test_no_business_rules_does_not_mark_result_partial_when_toggle_is_off():
    assert overall_verification_status(
        "SUCCESS", [], [], business_rules_available=False, business_rules_enabled=False
    ) == "SUCCESS"


def test_unexpected_failure_takes_priority_over_disabled_rules():
    assert overall_verification_status(
        "UNEXPECTED_FAILURE", [], [], business_rules_available=True, business_rules_enabled=False
    ) == "UNEXPECTED_FAILURE"
