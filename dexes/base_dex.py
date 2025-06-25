"""
Base DEX implementation for Monad Testnet Swapper
Abstract base class that all DEX implementations should extend
"""
import os
import time
import logging
import abc
import random
from typing import Dict, List, Any, Optional, Tuple, Union
from web3 import Web3
from web3.contract import Contract
from web3.types import Wei, TxParams, TxReceipt, HexBytes

import config
import utils
from token_manager import TokenManager, TokenInfo

logger = logging.getLogger("base_dex")

class BaseDEX(abc.ABC):
    """
    Base class for all DEX implementations.
    Provides common functionality and defines the interface that all DEXes must implement.
    """
    
    def __init__(
        self, 
        web3: Web3, 
        wallet_address: str,
        private_key: str,
        token_manager: TokenManager,
        dex_config: config.DexConfig
    ):
        """
        Initialize the DEX
        
        Args:
            web3: Web3 instance
            wallet_address: Current wallet address
            private_key: Private key for transactions
            token_manager: Token manager instance
            dex_config: DEX configuration
        """
        self.web3 = web3
        self.wallet_address = to_checksum_address(wallet_address)
        self.private_key = private_key
        self.token_manager = token_manager
        self.dex_config = dex_config
        
        # Initialize router and factory contracts
        self.router_address = to_checksum_address(dex_config.router_address)
        self.factory_address = to_checksum_address(dex_config.factory_address) if dex_config.factory_address else None
        
        # Create contract instances
        self.router_contract = None
        self.factory_contract = None
        
        # Child classes must override these in load_contracts
        self.router_abi = []
        self.factory_abi = []
        
        # Load contracts with ABI
        self.load_contracts()
        
        logger.info(f"Initialized {dex_config.name} DEX with router: {self.router_address}")
    
    @abc.abstractmethod
    def load_contracts(self) -> None:
        """Load contract ABIs and create contract instances"""
        pass
    
    @abc.abstractmethod
    def get_amounts_out(
        self, 
        amount_in: int, 
        path: List[str]
    ) -> Tuple[List[int], float]:
        """
        Calculate the expected output amount for a swap
        
        Args:
            amount_in: Amount of input token in wei
            path: Swap path of token addresses
        
        Returns:
            Tuple of (list of output amounts for each step, price impact percentage)
        """
        pass
    
    @abc.abstractmethod
    def swap_mon_to_token(
        self, 
        token_symbol: str, 
        amount_mon: float,
        slippage: float = None
    ) -> Tuple[bool, Optional[HexBytes], Optional[str]]:
        """
        Swap MON to a specific token
        
        Args:
            token_symbol: Token symbol to swap to
            amount_mon: Amount of MON to swap
            slippage: Slippage tolerance (default: from DEX config)
        
        Returns:
            Tuple of (success flag, transaction hash if available, error message if failed)
        """
        pass
    
    @abc.abstractmethod
    def swap_token_to_mon(
        self, 
        token_symbol: str, 
        amount_token: float,
        slippage: float = None
    ) -> Tuple[bool, Optional[HexBytes], Optional[str]]:
        """
        Swap a specific token back to MON
        
        Args:
            token_symbol: Token symbol to swap from
            amount_token: Amount of token to swap
            slippage: Slippage tolerance (default: from DEX config)

from web3_utils import to_checksum_address

from web3_utils import from_wei
        
        Returns:
            Tuple of (success flag, transaction hash if available, error message if failed)
        """
        pass
    
    def get_mon_balance(self) -> float:
        """
        Get MON balance of current wallet
        
        Returns:
            Balance in MON
        """
        try:
            balance_wei = self.web3.eth.get_balance(self.wallet_address)
            balance_mon = self.from_wei(balance_wei, 'ether')
            logger.debug(f"Current MON Balance: {balance_mon} MON")
            return float(balance_mon)
        except Exception as e:
            logger.error(f"Error getting MON balance: {e}")
            return 0
    
    def get_token_contract(self, token_address: str) -> Contract:
        """
        Get token contract instance
        
        Args:
            token_address: Token contract address
            
        Returns:
            Web3 Contract instance
        """
        token_address = to_checksum_address(token_address)
        return self.web3.eth.contract(address=token_address, abi=config.ERC20_ABI)
    
    def approve_token(
        self, 
        token_address: str, 
        amount: int = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Approve router to spend tokens
        
        Args:
            token_address: Token address to approve
            amount: Amount to approve (default: max uint256)
            
        Returns:
            Tuple of (success flag, error message if failed)
        """
        try:
            token_address = to_checksum_address(token_address)
            token_contract = self.get_token_contract(token_address)
            
            # Use max uint256 if amount not specified
            if amount is None:
                amount = 2**256 - 1
            
            # Check current allowance first
            current_allowance = token_contract.functions.allowance(
                self.wallet_address, 
                self.router_address
            ).call()
            
            if current_allowance >= amount:
                logger.info(f"Token {token_address} already approved for {amount}")
                return True, None
            
            # Approve for spending
            tx = token_contract.functions.approve(
                self.router_address,
                amount
            ).build_transaction({
                'chainId': config.MONAD_CHAIN_ID,
                'gas': config.GAS_LIMIT_APPROVAL,
                'gasPrice': utils.estimate_gas_price(),
                'nonce': self.web3.eth.get_transaction_count(self.wallet_address),
                'from': self.wallet_address
            })
            
            # Sign and send transaction
            tx_hash, tx_receipt = utils.sign_and_send_transaction(
                self.web3, 
                tx, 
                self.private_key
            )
            
            logger.info(f"Approved {token_address} for {amount} to router {self.router_address}")
            return True, None
            
        except Exception as e:
            error_msg = f"Error approving token: {e}"
            logger.error(error_msg)
            return False, error_msg
    
    def verify_mon_balance(self, amount_needed: float) -> bool:
        """
        Verify MON balance is sufficient
        
        Args:
            amount_needed: Amount of MON needed
            
        Returns:
            True if sufficient, False otherwise
        """
        current_balance = self.get_mon_balance()
        
        # Add gas cost estimate (very rough estimate)
        gas_cost_estimate = self.from_wei(
            utils.estimate_gas_price() * config.GAS_LIMIT_MON_TO_TOKEN, 
            'ether'
        )
        total_needed = amount_needed + float(gas_cost_estimate)
        
        if current_balance < total_needed:
            logger.warning(
                f"Insufficient MON balance. Required: {total_needed}, "
                f"Available: {current_balance}"
            )
            return False
        return True
    
    def verify_token_balance(self, token_symbol: str, amount_needed: float) -> bool:
        """
        Verify token balance is sufficient
        
        Args:
            token_symbol: Token symbol
            amount_needed: Amount of token needed
            
        Returns:
            True if sufficient, False otherwise
        """
        token = self.token_manager.get_token_by_symbol(token_symbol)
        if not token:
            logger.warning(f"Unknown token: {token_symbol}")
            return False
        
        # Update balance
        current_balance = self.token_manager.update_token_balance(token_symbol)
        
        if current_balance < amount_needed:
            logger.warning(
                f"Insufficient {token_symbol} balance. Required: {amount_needed}, "
                f"Available: {current_balance}"
            )
            return False
        return True
    
    def perform_round_trip(
        self, 
        token_symbol: str, 
        amount_mon: float,
        slippage: float = None
    ) -> Dict[str, Any]:
        """
        Perform a round-trip swap: MON -> Token -> MON
        
        Args:
            token_symbol: Token symbol to swap with
            amount_mon: Amount of MON to start with
            slippage: Slippage tolerance for both legs
            
        Returns:
            Dictionary with swap results
        """
        result = {
            "success": False,
            "token": token_symbol,
            "dex": self.dex_config.name,
            "original_amount": amount_mon,
            "final_amount": 0,
            "net_change": 0,
            "time_taken": 0,
            "swap_to_token": {"success": False, "tx_hash": None, "error": None},
            "swap_to_mon": {"success": False, "tx_hash": None, "error": None}
        }
        
        start_time = time.time()
        
        # Check MON balance first
        if not self.verify_mon_balance(amount_mon):
            result["error"] = "Insufficient MON balance"
            return result
        
        # Record starting MON balance
        starting_balance = self.get_mon_balance()
        
        # Step 1: MON -> Token
        logger.info(f"Starting round-trip: {amount_mon} MON -> {token_symbol} -> MON on {self.dex_config.name}")
        
        swap_success, tx_hash, error = self.swap_mon_to_token(token_symbol, amount_mon, slippage)
        result["swap_to_token"]["success"] = swap_success
        result["swap_to_token"]["tx_hash"] = tx_hash.hex() if tx_hash else None
        result["swap_to_token"]["error"] = error
        
        if not swap_success:
            # Record swap failure in token manager
            self.token_manager.record_swap_result(token_symbol, False)
            
            result["error"] = f"Failed to swap MON to {token_symbol}: {error}"
            
            # Update final MON balance to account for gas used in failed transaction
            final_balance = self.get_mon_balance()
            result["final_amount"] = final_balance
            result["net_change"] = final_balance - starting_balance
            result["time_taken"] = time.time() - start_time
            
            return result
        
        # Allow a little time for transaction to propagate
        utils.random_delay(3, 5)
        
        # Update token balance
        token_balance = self.token_manager.update_token_balance(token_symbol)
        token = self.token_manager.get_token_by_symbol(token_symbol)
        
        if token_balance <= 0:
            self.token_manager.record_swap_result(token_symbol, False)
            result["error"] = f"Swap to {token_symbol} appeared successful but no tokens received"
            
            # Update final MON balance
            final_balance = self.get_mon_balance()
            result["final_amount"] = final_balance
            result["net_change"] = final_balance - starting_balance
            result["time_taken"] = time.time() - start_time
            
            return result
        
        # Calculate how much to swap back (95% of balance to account for dust)
        swap_back_amount = token_balance * 0.95
        
        # Wait a few seconds before second swap
        utils.random_delay(5, 10)
        
        # Step 2: Token -> MON
        logger.info(f"Swapping back: {swap_back_amount} {token_symbol} -> MON")
        
        swap_back_success, tx_hash_back, error_back = self.swap_token_to_mon(
            token_symbol, 
            swap_back_amount,
            slippage
        )
        
        result["swap_to_mon"]["success"] = swap_back_success
        result["swap_to_mon"]["tx_hash"] = tx_hash_back.hex() if tx_hash_back else None
        result["swap_to_mon"]["error"] = error_back
        
        # Record swap result
        self.token_manager.record_swap_result(token_symbol, swap_back_success)
        
        # Update final MON balance
        final_balance = self.get_mon_balance()
        result["final_amount"] = final_balance
        result["net_change"] = final_balance - starting_balance
        result["time_taken"] = time.time() - start_time
        
        if swap_back_success:
            result["success"] = True
            logger.info(
                f"Round-trip completed successfully: {amount_mon} MON -> {token_symbol} -> "
                f"{final_balance} MON. Net change: {result['net_change']} MON"
            )
        else:
            result["error"] = f"Failed to swap {token_symbol} back to MON: {error_back}"
            logger.warning(
                f"Round-trip partially failed. First leg succeeded but second failed: {error_back}"
            )
        
        return result
    
    def perform_random_swaps(
        self, 
        num_swaps: int = 3, 
        mon_per_swap: float = 0.01, 
        slippage: float = None
    ) -> Dict[str, Any]:
        """
        Perform multiple random MON -> token -> MON swaps
        
        Args:
            num_swaps: Number of swap cycles to perform
            mon_per_swap: MON amount for each swap
            slippage: Slippage tolerance
            
        Returns:
            Dictionary with swap results
        """
        # First get potential tokens
        active_tokens = self.token_manager.get_potential_swap_tokens(self.dex_config)
        
        if not active_tokens:
            return {
                "success": False,
                "error": "No tokens found for swapping"
            }
        
        # Initialize results
        results = {
            "dex": self.dex_config.name,
            "total_swaps_attempted": 0,
            "successful_swaps": 0,
            "failed_swaps": 0,
            "tokens_swapped": [],
            "initial_mon": self.get_mon_balance(),
            "final_mon": 0,
            "mon_spent": 0,
            "start_time": time.time(),
            "end_time": None,
            "swap_results": []
        }
        
        # Prepare token list with priority
        # Prioritize tokens with good success ratios
        token_priorities = {}
        for symbol in active_tokens:
            token = self.token_manager.get_token_by_symbol(symbol)
            if token:
                # Calculate priority score based on success ratio and whether it's a priority token
                priority = token.success_ratio() * 10
                if symbol in config.PRIORITY_TOKENS:
                    priority += 5
                token_priorities[symbol] = priority
        
        # Sort tokens by priority
        prioritized_tokens = sorted(
            active_tokens,
            key=lambda s: token_priorities.get(s, 0),
            reverse=True
        )
        
        # Now start swapping
        swap_count = 0
        tokens_tried = set()
        
        while swap_count < num_swaps and prioritized_tokens:
            # Pick next token (with some randomness for exploration)
            if random.random() < 0.8:  # 80% chance to use prioritized order
                token_to_swap = prioritized_tokens[0]
                prioritized_tokens = prioritized_tokens[1:] + [prioritized_tokens[0]]  # Rotate list
            else:
                # 20% chance to pick randomly for exploration
                token_to_swap = random.choice(prioritized_tokens)
            
            tokens_tried.add(token_to_swap)
            
            logger.info(f"Swap cycle {swap_count + 1}/{num_swaps}")
            logger.info(f"Selected token: {token_to_swap}")
            
            # Perform round-trip swap
            swap_result = self.perform_round_trip(token_to_swap, mon_per_swap, slippage)
            
            # Update results
            results["total_swaps_attempted"] += 1
            results["swap_results"].append(swap_result)
            
            if swap_result["success"]:
                results["successful_swaps"] += 1
                results["tokens_swapped"].append(token_to_swap)
            else:
                results["failed_swaps"] += 1
                
                # If MON to token swap failed, try different token
                if not swap_result["swap_to_token"]["success"]:
                    prioritized_tokens.remove(token_to_swap)
            
            swap_count += 1
            
            # Add random delay between swap cycles
            if swap_count < num_swaps:
                utils.random_delay(
                    config.MIN_DELAY_BETWEEN_SWAPS, 
                    config.MAX_DELAY_BETWEEN_SWAPS
                )
        
        # Calculate final stats
        results["end_time"] = time.time()
        results["duration_minutes"] = (results["end_time"] - results["start_time"]) / 60
        results["final_mon"] = self.get_mon_balance()
        results["mon_spent"] = results["initial_mon"] - results["final_mon"]
        
        logger.info(f"Random swap session completed using {self.dex_config.name} DEX")
        logger.info(f"Initial MON: {results['initial_mon']}")
        logger.info(f"Final MON: {results['final_mon']}")
        logger.info(f"MON difference: {results['mon_spent']}")
        logger.info(f"Successful swaps: {results['successful_swaps']}/{num_swaps}")
        
        return results