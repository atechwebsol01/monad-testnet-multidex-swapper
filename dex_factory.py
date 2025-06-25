"""
DEX Factory for creating and managing DEX instances
"""
import logging
from typing import Dict, Optional, Any, List
from web3 import Web3

import config
import utils
from token_manager import TokenManager
from dexes.base_dex import BaseDEX
from dexes.uniswap import UniswapDEX
from dexes.kuru import KuruDEX
from dexes.nadfun import NadFunDEX

logger = logging.getLogger("dex_factory")

# Import additional DEX implementations as they are created
# from dexes.izumi import IzumiDEX
# from dexes.rubic import RubicDEX

class DEXFactory:
    """Factory for creating and managing DEX instances"""
    
    def __init__(self, web3: Web3, wallet_address: str, private_key: str, token_manager: TokenManager):
        """
        Initialize the DEX factory
        
        Args:
            web3: Web3 instance
            wallet_address: Wallet address
            private_key: Private key
            token_manager: Token manager instance
        """
        self.web3 = web3
        self.wallet_address = wallet_address
        self.private_key = private_key
        self.token_manager = token_manager
        
        # Store DEX instances by key
        self.dex_instances: Dict[str, BaseDEX] = {}
        
        # Initialize available DEX implementations
        self.dex_implementations = {
            "uniswap": UniswapDEX,
            "kuru": KuruDEX,
            "nadfun": NadFunDEX,
            # Add more DEXes as they are implemented
            # "izumi": IzumiDEX,
            # "rubic": RubicDEX,
        }
        
        # Keep track of recommended DEX order based on success rate
        self.dex_success_rate: Dict[str, float] = {
            dex_key: 0.5  # Start with neutral 50% success rate
            for dex_key in self.dex_implementations.keys()
        }
    
    def create_dex(self, dex_key: str) -> Optional[BaseDEX]:
        """
        Create or retrieve a DEX instance
        
        Args:
            dex_key: DEX key from config
            
        Returns:
            BaseDEX instance or None if not available
        """
        # Return cached instance if available
        if dex_key in self.dex_instances:
            return self.dex_instances[dex_key]
        
        # Check if DEX is in implementations
        if dex_key not in self.dex_implementations:
            logger.warning(f"DEX implementation not found: {dex_key}")
            return None
        
        # Check if DEX config exists
        if dex_key not in config.DEX_CONFIGS:
            logger.warning(f"DEX configuration not found: {dex_key}")
            return None
        
        # Get DEX config
        dex_config = config.DEX_CONFIGS[dex_key]
        
        # Create DEX instance
        try:
            dex_class = self.dex_implementations[dex_key]
            dex_instance = dex_class(
                web3=self.web3,
                wallet_address=self.wallet_address,
                private_key=self.private_key,
                token_manager=self.token_manager,
                dex_config=dex_config
            )
            
            # Cache the instance
            self.dex_instances[dex_key] = dex_instance
            
            logger.info(f"Created DEX instance: {dex_config.name}")
            return dex_instance
            
        except Exception as e:
            logger.error(f"Error creating DEX instance for {dex_key}: {e}")
            return None
    
    def get_all_dexes(self) -> List[BaseDEX]:
        """
        Get instances of all available DEXes
        
        Returns:
            List of BaseDEX instances
        """
        dexes = []
        for dex_key in self.dex_implementations.keys():
            dex = self.create_dex(dex_key)
            if dex:
                dexes.append(dex)
        return dexes
    
    def get_recommended_dex(self) -> Optional[BaseDEX]:
        """
        Get the recommended DEX based on success rate
        
        Returns:
            Recommended BaseDEX instance
        """
        if not self.dex_success_rate:
            return self.create_dex("uniswap")  # Default to Uniswap
        
        # Sort by success rate
        dex_keys = sorted(
            self.dex_success_rate.keys(),
            key=lambda k: self.dex_success_rate[k],
            reverse=True
        )
        
        # Return first available
        for key in dex_keys:
            dex = self.create_dex(key)
            if dex:
                return dex
        
        return None
    
    def update_dex_success_rate(self, dex_key: str, success: bool) -> None:
        """
        Update the success rate for a DEX
        
        Args:
            dex_key: DEX key
            success: Whether the operation was successful
        """
        if dex_key not in self.dex_success_rate:
            self.dex_success_rate[dex_key] = 0.5  # Start with neutral
        
        # Update with exponential moving average
        alpha = 0.3  # Weight for new data point
        current_rate = self.dex_success_rate[dex_key]
        new_data = 1.0 if success else 0.0
        
        self.dex_success_rate[dex_key] = current_rate * (1 - alpha) + new_data * alpha
        
        logger.debug(f"Updated success rate for {dex_key}: {self.dex_success_rate[dex_key]:.2f}")
    
    def get_dex_success_rates(self) -> Dict[str, float]:
        """
        Get success rates for all DEXes
        
        Returns:
            Dictionary of DEX keys to success rates
        """
        return {k: round(v, 2) for k, v in self.dex_success_rate.items()}