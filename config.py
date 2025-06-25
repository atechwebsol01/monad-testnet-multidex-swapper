"""
Configuration module for Monad Testnet Swapper
Contains all constants, contract addresses, and centralized configuration
"""
import os
from pathlib import Path
from typing import Dict, List, Optional, Set, Any

# Network Configuration
MONAD_CHAIN_ID = 10143
MONAD_TESTNET_RPC = "https://testnet-rpc.monad.xyz"
MONAD_EXPLORER = "https://testnet.monadexplorer.com"

# Gas Configuration
DEFAULT_GAS_PRICE_GWEI = 60  # Default gas price in gwei
MIN_GAS_PRICE_GWEI = 50      # Minimum gas price to use
MAX_GAS_PRICE_GWEI = 120     # Maximum gas price to use
GAS_PRICE_BOOST = 1.2        # Factor to multiply gas price for priority
GAS_LIMIT_MON_TO_TOKEN = 800000  # Gas limit for MON to token swaps
GAS_LIMIT_TOKEN_TO_MON = 800000  # Gas limit for token to MON swaps
GAS_LIMIT_APPROVAL = 300000      # Gas limit for token approvals

# Transaction Configuration
DEFAULT_SLIPPAGE = 0.10      # Default slippage tolerance (10%)
LOW_SLIPPAGE = 0.05          # Low slippage tolerance (5%)
HIGH_SLIPPAGE = 0.20         # High slippage tolerance (20%)
TRANSACTION_DEADLINE = 300   # Transaction deadline in seconds (5 minutes)
MAX_RETRIES = 3              # Maximum number of retries for failed transactions
RETRY_DELAY = 3              # Delay between retries in seconds
MIN_AMOUNT_MON = 0.001       # Minimum amount of MON to swap

# Common Contract Addresses
WRAPPED_MON_ADDRESS = "0x760AfE86e5de5fa0Ee542fc7B7B713e1c5425701"  # WMON
MULTICALL_ADDRESS = "0xcA11bde05977b3631167028862bE2a173976CA11"    # Multicall3
PERMIT2_ADDRESS = "0x000000000022d473030f116ddee9f6b43ac78ba3"      # Permit2

# DEX Configuration
class DexConfig:
    def __init__(
        self, 
        name: str,
        type: str,
        router_address: str,
        factory_address: Optional[str] = None,
        enabled: bool = True,
        gas_multiplier: float = 1.0,
        recommended_slippage: float = DEFAULT_SLIPPAGE
    ):
        self.name = name
        self.type = type
        self.router_address = router_address
        self.factory_address = factory_address
        self.enabled = enabled
        self.gas_multiplier = gas_multiplier
        self.recommended_slippage = recommended_slippage

# DEX Configurations
DEX_CONFIGS = {
    "uniswap": DexConfig(
        name="Uniswap",
        type="uniswap",
        router_address="0xfb8e1c3b833f9e67a71c859a132cf783b645e436",
        factory_address="0xc730a56e28defb9d24bd2510b04b7428ebee481a",
        gas_multiplier=1.2,
        recommended_slippage=0.10
    ),
    "kuru": DexConfig(
        name="Kuru.io",
        type="kuru",
        router_address="0xc816865f172d640d93712C68a7E1F83F3fA63235",
        gas_multiplier=1.3,  # Higher gas as Kuru might be more complex
        recommended_slippage=0.12
    ),
    "izumi": DexConfig(
        name="iZUMi Finance",
        type="izumi",
        router_address="0xF6FFe4f3FdC8BBb7F70FFD48e61f17D1e343dDfD",
        factory_address="0x64c2F1306b4ED3183E7B345158fd01c19C0d8c5E",
        gas_multiplier=1.3,  # Higher gas for more complex operations
        recommended_slippage=0.15
    ),
    "rubic": DexConfig(
        name="Rubic",
        type="rubic",
        router_address="0xAf14797CcF963B1e3d028a9d51853acE16aedBA1",
        gas_multiplier=1.4,
        recommended_slippage=0.15  # Higher slippage because Rubic is an aggregator
    ),
    "nadfun": DexConfig(
        name="NAD.fun",
        type="nadfun",
        router_address="0xAf14797CcF963B1e3d028a9d51853acE16aedBA1",
        gas_multiplier=1.3,
        recommended_slippage=0.12
    )
}

# Default Tokens on Monad Testnet
DEFAULT_TOKENS = {
    'ETH': "0x836047a99e11f376522b447bffb6e3495dd0637c",
    'DAK': "0x0f0bdebf0f83cd1ee3974779bcb7315f9808c714",
    'YAKI': "0xfe140e1dce99be9f4f15d657cd9b7bf622270c50",
    'CHOG': "0xe0590015a873bf326bd645c3e1266d4db41c4e6b",
    'aprMON': "0xb2f82d0f38dc453d596ad40a37799446cc89274a",
    'WSOL': "0x5387C85A4965769f6B0Df430638a1388493486F1",
    'USDC': "0xf817257fed379853cDe0fa4F97AB987181B1E5Ea",
    'USDT': "0x88b8E2161DEDC77EF4ab7585569D2415a1C1055D",
    'WBTC': "0xcf5a6076cfa32686c0Df13aBaDa2b40dec133F1d",
    'WETH': "0xB5a30b0FDc5EA94A52fDc42e3E9760Cb8449Fb37",
    'fMON': "0x89e4a70de5f2ae468b18b6b6300b249387f9adf0",
    'gMON': "0xaeef2f6b429cb59c9b2d7bb2141ada993e8571c3",
    'fUSD': "0xbb444821e159dd6401bb92fb18c2ac0a37113025",
    'shMON': "0x3a98250f98dd388c211206983453837c8365bdc1",
    'sMON': "0x07aabd925866e8353407e67c1d157836f7ad923e",
    'kMON': "0xe1d2439b75fb9746e7bc6cb777ae10aa7f7ef9c5",
    'CVE': "0xb5481b57ff4e23ea7d2fda70f3137b16d0d99118"
}

# Token priority for automated swaps - tokens with higher likelihood of successful swaps
# Updated based on Monad Testnet explorer data showing high holder counts
PRIORITY_TOKENS = ['fMON', 'aprMON', 'DAK', 'CHOG', 'YAKI', 'gMON', 'ETH', 'USDC', 'WBTC', 'USDT']

# Logging Configuration
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FILE = "monad_swapper.log"
LOG_FORMAT = "%(asctime)s - %(levelname)s - %(name)s - %(funcName)s(): %(message)s"

# Random Delay Configuration for automation
MIN_DELAY_BETWEEN_TXS = 5     # Minimum delay between transactions in seconds
MAX_DELAY_BETWEEN_TXS = 15    # Maximum delay between transactions in seconds
MIN_DELAY_BETWEEN_SWAPS = 10  # Minimum delay between swap pairs in seconds
MAX_DELAY_BETWEEN_SWAPS = 30  # Maximum delay between swap pairs in seconds

# Wallet Configuration
DEFAULT_WALLET_FILE = "wallets.json"
WALLET_FILE_ENV_VAR = "WALLET_FILE"
PRIVATE_KEY_ENV_VAR = "PRIVATE_KEY"
WALLET_ADDRESS_ENV_VAR = "MONAD_WALLET_ADDRESS"

# User Interface Configuration
BANNER = """
╔═══════════════════════════════════════════════════════════════════╗
║                                                                   ║
║     ███╗   ███╗ ██████╗ ███╗   ██╗ █████╗ ██████╗                ║
║     ████╗ ████║██╔═══██╗████╗  ██║██╔══██╗██╔══██╗               ║
║     ██╔████╔██║██║   ██║██╔██╗ ██║███████║██║  ██║               ║
║     ██║╚██╔╝██║██║   ██║██║╚██╗██║██╔══██║██║  ██║               ║
║     ██║ ╚═╝ ██║╚██████╔╝██║ ╚████║██║  ██║██████╔╝               ║
║     ╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝  ╚═╝╚═════╝                ║
║                                                                   ║
║             TESTNET MULTI-DEX SWAPPER V2.0                       ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
"""

# Required contract ABIs
ERC20_ABI = [
    {
        "constant": False,
        "inputs": [
            {"name": "spender", "type": "address"},
            {"name": "amount", "type": "uint256"}
        ],
        "name": "approve",
        "outputs": [{"name": "", "type": "bool"}],
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [{"name": "account", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"name": "", "type": "uint256"}],
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "decimals",
        "outputs": [{"name": "", "type": "uint8"}],
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "symbol",
        "outputs": [{"name": "", "type": "string"}],
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "name",
        "outputs": [{"name": "", "type": "string"}],
        "type": "function"
    }
]

# Create a function to get working directory for file paths
def get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.absolute()

def get_file_path(filename: str) -> str:
    """Get the full path for a file in the project directory."""
    return os.path.join(get_project_root(), filename)