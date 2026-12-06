import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook

@pytest.fixture
def base_payload():
    return {
        "order_id": "TT-9982347102934",
        "affiliate_id": "creator_8829",
        "gross_commission": 45.5,
        "shipping_subsidy_reversal": 12.2,
        "is_eligible_for_clawback": True
    }

def test_reconcile_clawback_eligibility_invariants(base_payload):
    """Test primary clawback logic with standard sample payload."""
    ctx = {"tenant_id": "shop_123"}
    result = execute_action("reconcile_clawback_eligibility", base_payload, ctx)
    
    assert result["order_id"] == "TT-9982347102934"
    assert result["clawback_eligible"] is True
    assert result["amount"] == 57.70
    assert result["status"] == "PROCESSED"
    assert "timestamp" in result

def test_action_edge_cases():
    """Test various actions with B2B edge-case values."""
    ctx_with_token = {"access_token": "tok_123"}
    ctx_no_token = {"access_token": None}
    
    # Test margin calculation with zero values
    margin_payload = {"gross_commission": 0, "shipping_subsidy_reversal": 0}
    margin = execute_action("calculate_net_margin_post_return", margin_payload, {})
    assert margin["net"] == 0.00
    
    # Test margin calculation with high values
    high_val = {"gross_commission": 1000.00, "shipping_subsidy_reversal": 50.00}
    margin_high = execute_action("calculate_net_margin_post_return", high_val, {})
    # 1000 - (1000 * 0.05) - 50 = 900
    assert margin_high["net"] == 900.00
    
    # Test payout adjustment logic
    payout = execute_action("trigger_affiliate_payout_adjustment", {"order_id": "A1"}, ctx_with_token)
    assert payout["sync_status"] == "PENDING_SYNC"
    assert payout["provider"] == "TikTok_Shop_API"
    
    payout_offline = execute_action("trigger_affiliate_payout_adjustment", {"order_id": "A1"}, ctx_no_token)
    assert payout_offline["sync_status"] == "OFFLINE_QUEUED"
    assert payout_offline["provider"] == "Internal_Ledger"

def test_handle_webhook_integration():
    """Verify handle_webhook correctly routes and marks as handled."""
    payload = {"order_id": "ORD-123", "gross_commission": 100.0}
    ctx = {"tenant_id": "shop_123"}
    
    # Test valid event
    response = handle_webhook("order.refunded", payload, ctx)
    assert response["handled"] is True
    assert response["event_type"] == "order.refunded"
    assert "result" in response
    
    # Test unsupported event
    bad_response = handle_webhook("order.created", payload, ctx)
    assert bad_response["handled"] is False
    assert bad_response["reason"] == "unsupported_event"

def test_boundary_and_invalid_resilience():
    """Test resilience against malformed inputs and boundary values."""
    # Test non-numeric strings in decimal conversion
    bad_payload = {"gross_commission": "invalid", "shipping_subsidy_reversal": "abc"}
    result = execute_action("calculate_net_margin_post_return", bad_payload, {})
    assert result["net"] == 0.00
    
    # Test negative values
    neg_payload = {"gross_commission": -100.00, "shipping_subsidy_reversal": -10.00}
    result_neg = execute_action("calculate_net_margin_post_return", neg_payload, {})
    # -100 - (-5) - (-10) = -85
    assert result_neg["net"] == -85.00
    
    # Test unsupported action exception
    with pytest.raises(ValueError, match="Unsupported action: unknown_action"):
        execute_action("unknown_action", {}, {})