from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


load_dotenv()


class Settings(BaseSettings):
    mongodb_uri: str = Field(default="mongodb://localhost:27017", alias="MONGODB_URI")
    mongodb_database: str = Field(default="agentic_freelance_marketplace", alias="MONGODB_DATABASE")
    algorand_network: str = Field(default="testnet", alias="ALGORAND_NETWORK")
    algod_server: str = Field(default="https://testnet-api.algonode.cloud", alias="ALGOD_SERVER")
    algod_token: str = Field(default="", alias="ALGOD_TOKEN")
    algorand_creator_mnemonic: str = Field(default="", alias="ALGORAND_CREATOR_MNEMONIC")
    algorand_escrow_mnemonic: str = Field(default="", alias="ALGORAND_ESCROW_MNEMONIC")
    x402_facilitator_url: str = Field(default="https://facilitator.goplausible.xyz", alias="X402_FACILITATOR_URL")
    x402_network: str = Field(default="algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=", alias="X402_NETWORK")
    x402_asset: str = Field(default="10458941", alias="X402_ASSET")
    x402_payment_token: str = Field(default="USDC", alias="PAYMENT_TOKEN")
    x402_payment_recipient: str = Field(default="", alias="PAYMENT_RECIPIENT")
    x402_payment_amount: float = Field(default=0.01, alias="X402_PAYMENT_AMOUNT", gt=0)
    x402_timeout_seconds: int = Field(default=300, alias="X402_TIMEOUT_SECONDS")
    max_revisions: int = Field(default=2, alias="MAX_REVISIONS", ge=0)
    requirement_agent_provider: str = Field(default="openai", alias="REQUIREMENT_AGENT_PROVIDER")
    requirement_agent_api_key: str = Field(default="", alias="REQUIREMENT_AGENT_API_KEY")
    requirement_agent_base_url: str = Field(default="https://api.openai.com/v1", alias="REQUIREMENT_AGENT_BASE_URL")
    requirement_agent_model: str = Field(default="gpt-4.1-mini", alias="REQUIREMENT_AGENT_MODEL")
    requirement_agent_timeout_seconds: float = Field(default=30, alias="REQUIREMENT_AGENT_TIMEOUT_SECONDS")
    auth_secret: str = Field(default="change-this-development-secret", alias="AUTH_SECRET")
    proofrail_api_key: str = Field(default="local-proofrail-key", alias="PROOFRAIL_API_KEY")
    webforge_url: str = Field(default="http://localhost:8080", alias="WEBFORGE_URL")
    webforge_api_key: str = Field(default="local-webforge-key", alias="WEBFORGE_API_KEY")
    webforge_workspace_root: str = Field(default=r"C:\Users\sriya\OneDrive\Desktop\developer\webforge\workspaces", alias="WEBFORGE_WORKSPACE_ROOT")
    client_agent_url: str = Field(default="http://localhost:8000", alias="CLIENT_AGENT_URL")
    client_agent_api_key: str = Field(default="local-client-key", alias="CLIENT_AGENT_API_KEY")
    payment_mode: str = Field(default="mock", alias="PAYMENT_MODE")
    cors_origins: list[str] = Field(default_factory=lambda: ["*"], alias="CORS_ORIGINS")
    public_proofrail_url: str = Field(default="http://localhost:9090", alias="PUBLIC_PROOFRAIL_URL")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    def validate_real_payment(self) -> None:
        if self.payment_mode.lower() != "real":
            return
        if self.x402_network != "algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=":
            raise ValueError("Real payment mode requires Algorand Testnet x402 network")
        token = self.x402_payment_token.upper()
        expected_asset = "0" if token == "ALGO" else "10458941" if token == "USDC" else ""
        if not expected_asset or self.x402_asset != expected_asset:
            raise ValueError("Real payment mode requires PAYMENT_TOKEN=ALGO/X402_ASSET=0 or PAYMENT_TOKEN=USDC/X402_ASSET=10458941")
        if not self.x402_facilitator_url:
            raise ValueError("X402_FACILITATOR_URL is required in real payment mode")
        if not self.x402_payment_recipient:
            raise ValueError("PAYMENT_RECIPIENT is required in real payment mode")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
