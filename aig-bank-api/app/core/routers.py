"""Application router configuration."""

from fastapi import FastAPI

from ..api.lending.lending_router import router as lending_router
from ..api.partner.partner_router import router as partner_router
from ..api.realtime.ws_router import router as realtime_router
from ..api.routers.admin_router import router as admin_router
from ..api.routers.api_keys_router import router as api_keys_router
from ..api.routers.auth_router import router as auth_router
from ..api.routers.banker_router import router as banker_router
from ..api.routers.credit_card_router import router as credit_card_router
from ..api.routers.health_router import router as health_router
from ..api.routers.registration_router import router as registration_router
from ..api.routers.request_router import router as request_router
from ..api.routers.savings_router import router as savings_router
from ..api.routers.transaction_router import router as transaction_router
from ..api.routers.user_router import router as user_router
from ..api.soap.payments_soap_router import router as soap_payments_router
from ..api.statements.payee_memo_router import banker_router as payee_memo_banker_router, router as payee_memo_router
from ..api.statements.preferences_router import router as preferences_router
from ..api.statements.statements_router import router as statements_router
from ..api.xml_api.statements_xml_router import router as xml_statements_router
from ..graphql_api.schema import graphql_router
from .constants import PARTNER_API_PREFIX


def setup_routers(app: FastAPI, api_prefix: str) -> None:
    """Set up application routers."""
    app.include_router(health_router)

    app.include_router(registration_router, prefix=api_prefix)
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(user_router, prefix=api_prefix)
    app.include_router(api_keys_router, prefix=api_prefix)
    app.include_router(credit_card_router, prefix=api_prefix)
    app.include_router(lending_router, prefix=api_prefix)
    app.include_router(request_router, prefix=api_prefix)
    app.include_router(transaction_router, prefix=api_prefix)
    app.include_router(savings_router, prefix=api_prefix)
    app.include_router(banker_router, prefix=api_prefix)
    app.include_router(admin_router, prefix=api_prefix)
    app.include_router(statements_router, prefix=api_prefix)
    app.include_router(payee_memo_router, prefix=api_prefix)
    app.include_router(payee_memo_banker_router, prefix=api_prefix)
    app.include_router(preferences_router, prefix=api_prefix)
    app.include_router(xml_statements_router, prefix=api_prefix)

    app.include_router(partner_router, prefix=PARTNER_API_PREFIX)

    app.include_router(graphql_router, tags=["GraphQL"])

    app.include_router(soap_payments_router)

    app.include_router(realtime_router)
