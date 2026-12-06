import json
import hashlib
import hmac
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from typing import Any, Dict

def _to_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0.00")

def _validate_pix_key(key: str) -> bool:
    """Validates Brazilian PIX key format (simplified regex for demonstration)."""
    return bool(re.match(r'^[a-zA-Z0-9-]{36}$', key))

def _calculate_margin_waterfall(gross: Decimal, subsidy: Decimal, fee_rate: Decimal = Decimal("0.05")) -> Dict[str, Decimal]:
    """Computes net margin after TikTok Shop marketplace fees and shipping reversals."""
    marketplace_fee = gross * fee_rate
    net = gross - marketplace_fee - subsidy
    return {"gross": gross, "fee": marketplace_fee, "subsidy_reversal": subsidy, "net": net}

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """Executes domain logic for TikTok Shop Creator-Affiliate Clawback Shield."""
    order_id = payload.get("order_id", "UNKNOWN")
    gross = _to_decimal(payload.get("gross_commission", 0))
    subsidy = _to_decimal(payload.get("shipping_subsidy_reversal", 0))
    
    if action == "reconcile_clawback_eligibility":
        is_eligible = payload.get("is_eligible_for_clawback", False)
        clawback_amount = (gross + subsidy) if is_eligible else Decimal("0.00")
        return {
            "order_id": order_id,
            "clawback_eligible": is_eligible,
            "amount": float(clawback_amount),
            "timestamp": datetime.utcnow().isoformat(),
            "status": "PROCESSED"
        }

    elif action == "calculate_net_margin_post_return":
        waterfall = _calculate_margin_waterfall(gross, subsidy)
        return {k: float(v) for k, v in waterfall.items()}

    elif action == "trigger_affiliate_payout_adjustment":
        # Simulate API sync if token exists
        token = tenant_ctx.get("access_token")
        sync_status = "PENDING_SYNC" if token else "OFFLINE_QUEUED"
        return {
            "order_id": order_id,
            "adjustment_type": "DEBIT",
            "sync_status": sync_status,
            "provider": "TikTok_Shop_API" if token else "Internal_Ledger"
        }
    
    raise ValueError(f"Unsupported action: {action}")

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Classifies and processes incoming TikTok Shop webhook events."""
    valid_events = ["order.refunded", "order.paid", "invoice.payment_failed"]
    
    if event_type not in valid_events:
        return {"handled": False, "event_type": event_type, "reason": "unsupported_event"}

    # Deterministic mapping
    action_map = {
        "order.refunded": "reconcile_clawback_eligibility",
        "invoice.payment_failed": "trigger_affiliate_payout_adjustment"
    }
    
    action = action_map.get(event_type, "calculate_net_margin_post_return")
    result = execute_action(action, payload, tenant_ctx)
    
    return {
        "handled": True,
        "event_type": event_type,
        "processed_at": datetime.utcnow().isoformat(),
        "result": result
    }

def verify_webhook_signature(payload_str: str, secret: str, signature: str) -> bool:
    """Verifies HMAC-SHA256 signature for TikTok Shop webhooks."""
    computed = hmac.new(
        secret.encode('utf-8'),
        payload_str.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(computed, signature)

# Example usage context
if __name__ == "__main__":
    sample_payload = {
        "order_id": "TT-9982347102934", 
        "affiliate_id": "creator_8829", 
        "gross_commission": 45.5, 
        "shipping_subsidy_reversal": 12.2, 
        "return_status": "fully_refunded", 
        "is_eligible_for_clawback": True, 
        "currency": "BRL"
    }
    ctx = {"tenant_id": "shop_123", "access_token": None}
    print(handle_webhook("order.refunded", sample_payload, ctx))