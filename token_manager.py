"""
Token management for Monad Testnet Swapper
Handles token discovery, tracking, and balance management
"""
import os
import time
import json
import logging
import requests
from typing import Dict, List, Set, Optional, Tuple, Any
from dataclasses import dataclass, field, asdict
from web3 import Web3
from web3.contract import Contract
from web3_utils import to_checksum_address

import config
import utils

logger = logging.getLogger("token_manager")

@dataclass
class TokenInfo:
    """Token information dataclass"""
    address: str
    symbol: str
    name: str = ""
    decimals: int = 18
    balance: float = 0
    balance_wei: int = 0
    last_updated: float = 0
    success_count: int = 0
    failure_count: int = 0
    liquidity_score: float = 0
    
    def success_ratio(self) -> float:
        """Calculate success ratio of trades with this token"""
        total = self.success_count + self.failure_count
        if total == 0:
            return 0.0
        return self.success_count / total
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return asdict(self)

class TokenManager:
    """Handles token discovery, tracking, and balance management"""
    
    def __init__(self, web3: Web3, wallet_address: str):
        """
        Initialize the token manager
        
        Args:
            web3: Web3 instance
            wallet_address: Current wallet address for checking balances
        """
        self.web3 = web3
        self.wallet_address = to_checksum_address(wallet_address)
        self.tokens: Dict[str, TokenInfo] = {}
        self.tokens_loaded = False
        
        # Store token symbols and addresses separately for quick lookups
        self.address_to_symbol: Dict[str, str] = {}
        self.symbol_to_address: Dict[str, str] = {}
        
        # Keep track of which tokens have verified liquidity with WMON
        self.verified_liquidity: Set[str] = set()
        
        # Load default tokens from configuration
        self._load_default_tokens()
        
        # Try to load token cache if available
        self._load_token_cache()
    
    def _load_default_tokens(self) -> None:
        """Load default tokens from configuration"""
        for symbol, address in config.DEFAULT_TOKENS.items():
            try:
                address_cs = to_checksum_address(address)
                token = TokenInfo(
                    address=address_cs,
                    symbol=symbol
                )
                self.tokens[symbol] = token
                self.address_to_symbol[address_cs.lower()] = symbol
                self.symbol_to_address[symbol] = address_cs
                logger.debug(f"Added default token: {symbol} at {address_cs}")
            except Exception as e:
                logger.warning(f"Error adding default token {symbol}: {e}")
    
    def _load_token_cache(self) -> None:
        """Load token cache from file if available"""
        cache_file = config.get_file_path("token_cache.json")
        
        if not os.path.exists(cache_file):
            logger.debug("No token cache found")
            return
            
        try:
            with open(cache_file, 'r') as f:
                cache_data = json.load(f)
                
            # Load token data
            for token_data in cache_data.get("tokens", []):
                symbol = token_data.get("symbol")
                address = token_data.get("address")
                
                if symbol and address and symbol not in self.tokens:
                    try:
                        address_cs = to_checksum_address(address)
                        token = TokenInfo(
                            address=address_cs,
                            symbol=symbol,
                            name=token_data.get("name", ""),
                            decimals=token_data.get("decimals", 18),
                            success_count=token_data.get("success_count", 0),
                            failure_count=token_data.get("failure_count", 0),
                            liquidity_score=token_data.get("liquidity_score", 0)
                        )
                        self.tokens[symbol] = token
                        self.address_to_symbol[address_cs.lower()] = symbol
                        self.symbol_to_address[symbol] = address_cs
                        logger.debug(f"Loaded cached token: {symbol} at {address_cs}")
                    except Exception as e:
                        logger.warning(f"Error loading cached token {symbol}: {e}")
            
            # Load verified liquidity info
            if "verified_liquidity" in cache_data:
                self.verified_liquidity = set(cache_data["verified_liquidity"])
                
            self.tokens_loaded = True
            logger.info(f"Loaded {len(self.tokens)} tokens from cache")
            
        except Exception as e:
            logger.warning(f"Error loading token cache: {e}")
    
    def save_token_cache(self) -> None:
        """Save token data to cache file"""
        try:
            cache_data = {
                "tokens": [token.to_dict() for token in self.tokens.values()],
                "verified_liquidity": list(self.verified_liquidity),
                "last_updated": time.time()
            }
            
            cache_file = config.get_file_path("token_cache.json")
            with open(cache_file, 'w') as f:
                json.dump(cache_data, f, indent=4)
                
            logger.debug(f"Saved token cache with {len(self.tokens)} tokens")
            
        except Exception as e:
            logger.warning(f"Error saving token cache: {e}")
    
    def discover_tokens(self, max_tokens: int = 100) -> Dict[str, TokenInfo]:
        """
        Discover available tokens on Monad testnet
        
        Args:
            max_tokens: Maximum number of tokens to discover
            
        Returns:
            Dictionary of discovered tokens
        """
        logger.info("Starting token discovery...")
        
        # Start with existing tokens
        discovered = self.tokens.copy()
        
        # Try to get additional tokens from Monad testnet explorer API
        try:
            logger.info("Fetching tokens from Monad testnet explorer...")
            url = 'https://testnet.socialscan.io/api/tokens/getTokens?sort=value&count=50'
            
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                tokens_data = response.json()
                
                for token in tokens_data.get('tokens', []):
                    try:
                        symbol = token.get('symbol')
                        address = token.get('address')
                        
                        if symbol and address and symbol not in discovered:
                            address_cs = to_checksum_address(address)
                            
                            # Get token details
                            token_info = self._get_token_info(address_cs)
                            if token_info:
                                discovered[symbol] = token_info
                                self.address_to_symbol[address_cs.lower()] = symbol
                                self.symbol_to_address[symbol] = address_cs
                                logger.info(f"Added token from explorer: {symbol} at {address_cs}")
                    except Exception as token_error:
                        logger.warning(f"Error processing explorer token: {token_error}")
            else:
                logger.warning(f"Explorer API responded with code {response.status_code}")
        except Exception as explorer_error:
            logger.warning(f"Error fetching tokens from explorer: {explorer_error}")
        
        # Try to get tokens from contracts (if we have factory addresses)
        for dex_key, dex_config in config.DEX_CONFIGS.items():
            if not dex_config.factory_address:
                continue
                
            try:
                logger.info(f"Looking for tokens using {dex_config.name} factory...")
                factory_address = to_checksum_address(dex_config.factory_address)
                
                # TODO: Implement factory-based token discovery
                # This would require ABI knowledge of each factory type
                
            except Exception as factory_error:
                logger.warning(f"Error discovering tokens from {dex_key} factory: {factory_error}")
        
        # Update instance tokens
        self.tokens = discovered
        self.tokens_loaded = True
        
        # Save to cache
        self.save_token_cache()
        
        logger.info(f"Token discovery completed. Found {len(discovered)} tokens.")
        return discovered
    
    def _get_token_info(self, address: str) -> Optional[TokenInfo]:
        """
        Get token information from contract
        
        Args:
            address: Token contract address
            
        Returns:
            TokenInfo object or None if error
        """
        try:
            # Create contract instance
            token_contract = self.web3.eth.contract(
                address=to_checksum_address(address), 
                abi=config.ERC20_ABI
            )
            
            # Try to get token info
            symbol = token_contract.functions.symbol().call()
            
            try:
                name = token_contract.functions.name().call()
            except Exception:
                name = symbol
                
            try:
                decimals = token_contract.functions.decimals().call()
            except Exception:
                decimals = 18
            
            # Create token info
            token = TokenInfo(
                address=to_checksum_address(address),
                symbol=symbol,
                name=name,
                decimals=decimals
            )
            
            return token
            
        except Exception as e:
            logger.warning(f"Error getting token info for {address}: {e}")
            return None
    
    def update_token_balance(self, symbol: str) -> float:
        """
        Update balance for a specific token
        
        Args:
            symbol: Token symbol
            
        Returns:
            Updated balance
        """
        if symbol not in self.tokens:
            logger.warning(f"Unknown token: {symbol}")
            return 0
            
        token = self.tokens[symbol]
        address = token.address
        
        try:
            token_contract = self.web3.eth.contract(
                address=address, 
                abi=config.ERC20_ABI
            )
            
            balance_wei = token_contract.functions.balanceOf(self.wallet_address).call()
            token.balance_wei = balance_wei
            token.balance = balance_wei / (10 ** token.decimals)
            token.last_updated = time.time()
            
            logger.debug(f"Updated balance for {symbol}: {token.balance}")
            return token.balance
            
        except Exception as e:
            logger.warning(f"Error updating balance for {symbol}: {e}")
            return 0
    
    def update_all_balances(self) -> None:
        """Update balances for all tokens"""
        for symbol in list(self.tokens.keys()):
            self.update_token_balance(symbol)
    
    def check_liquidity(self, symbol: str, dex_config: config.DexConfig) -> bool:
        """
        Check if a token has liquidity with WMON on the specified DEX
        
        Args:
            symbol: Token symbol
            dex_config: DEX configuration
            
        Returns:
            True if liquidity exists, False otherwise
        """
        if symbol not in self.tokens:
            logger.warning(f"Unknown token for liquidity check: {symbol}")
            return False
            
        token = self.tokens[symbol]
        
        # Already verified
        if token.address.lower() in self.verified_liquidity:
            return True
            
        # Skip WMON itself
        if token.address.lower() == config.WRAPPED_MON_ADDRESS.lower():
            return False
            
        try:
            # On Monad testnet, we should primarily use holder count rather than 
            # explicit liquidity checks, since many tokens show no market data
            # but still have active pairs
            
            # For now, consider all tokens from the original config as having liquidity
            if symbol in config.DEFAULT_TOKENS:
                self.verified_liquidity.add(token.address.lower())
                return True
            
            # Also trust priority tokens from configuration
            if symbol in config.PRIORITY_TOKENS:
                self.verified_liquidity.add(token.address.lower())
                return True
            
            # For other discovered tokens, we'll take a chance if they have a valid address
            if token.address.startswith("0x"):
                # Mark as potential liquidity
                self.verified_liquidity.add(token.address.lower())
                return True
                
            return False
            
        except Exception as e:
            logger.warning(f"Error checking liquidity for {symbol}: {e}")
            return False
    
    def get_potential_swap_tokens(self, dex_config: config.DexConfig) -> List[str]:
        """
        Get list of potential tokens for swapping on the specified DEX
        
        Args:
            dex_config: DEX configuration
            
        Returns:
            List of token symbols for potential swaps
        """
        if not self.tokens_loaded:
            self.discover_tokens()
            
        # Update all balances
        self.update_all_balances()
        
        # First, check liquidity for all tokens
        for symbol in list(self.tokens.keys()):
            self.check_liquidity(symbol, dex_config)
        
        # Priority tokens with verified liquidity
        priority_tokens = [
            symbol for symbol in config.PRIORITY_TOKENS
            if symbol in self.tokens and 
               self.tokens[symbol].address.lower() in self.verified_liquidity
        ]
        
        # Other tokens with verified liquidity
        other_tokens = [
            symbol for symbol in self.tokens
            if symbol not in priority_tokens and
               self.tokens[symbol].address.lower() in self.verified_liquidity
        ]
        
        # Combine lists with priority tokens first
        potential_tokens = priority_tokens + other_tokens
        
        logger.info(f"Found {len(potential_tokens)} potential swap tokens for {dex_config.name}")
        return potential_tokens
    
    def record_swap_result(self, symbol: str, success: bool) -> None:
        """
        Record the success or failure of a swap
        
        Args:
            symbol: Token symbol
            success: Whether the swap was successful
        """
        if symbol not in self.tokens:
            return
            
        token = self.tokens[symbol]
        
        if success:
            token.success_count += 1
        else:
            token.failure_count += 1
            
        # Update liquidity score based on success ratio
        total = token.success_count + token.failure_count
        if total > 0:
            # More weight to recent results using decay factor
            decay = 0.8
            token.liquidity_score = (
                decay * token.liquidity_score + 
                (1 - decay) * (1.0 if success else 0.0)
            )
        
        # Save updated stats
        self.save_token_cache()
    
    def get_token_by_symbol(self, symbol: str) -> Optional[TokenInfo]:
        """
        Get token by symbol
        
        Args:
            symbol: Token symbol
            
        Returns:
            TokenInfo or None if not found
        """
        return self.tokens.get(symbol)
    
    def get_token_by_address(self, address: str) -> Optional[TokenInfo]:
        """
        Get token by address
        
        Args:
            address: Token address
            
        Returns:
            TokenInfo or None if not found
        """
        address_lower = address.lower()
        if address_lower in self.address_to_symbol:
            symbol = self.address_to_symbol[address_lower]
            return self.tokens.get(symbol)
        return None
    
    def get_top_tokens(self, count: int = 5) -> List[TokenInfo]:
        """
        Get top tokens sorted by liquidity score
        
        Args:
            count: Number of tokens to return
            
        Returns:
            List of top tokens
        """
        sorted_tokens = sorted(
            self.tokens.values(),
            key=lambda t: t.liquidity_score,
            reverse=True
        )
        return sorted_tokens[:count]