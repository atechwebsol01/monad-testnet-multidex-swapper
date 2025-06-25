"""
NAD.fun-specific DEX implementation for Monad Testnet
"""
import time
import logging
import traceback
import random
from typing import Dict, List, Any, Optional, Tuple
from web3 import Web3
from web3.contract import Contract
from web3.types import Wei, TxParams, TxReceipt, HexBytes

import config
import utils
from token_manager import TokenManager, TokenInfo
from dexes.base_dex import BaseDEX

logger = logging.getLogger("nadfun")

class NadFunDEX(BaseDEX):
    """NAD.fun DEX implementation for Monad Testnet"""
    
    def load_contracts(self) -> None:
        """Load NAD.fun-specific contract ABIs and create contract instances"""
        # NAD.fun uses a different interface than Uniswap
        self.router_abi = [
            # buy - for MON to token swaps
            {
                "type": "function",
                "name": "buy",
                "inputs": [
                    {"name": "amountIn", "type": "uint256", "internalType": "uint256"},
                    {"name": "fee", "type": "uint256", "internalType": "uint256"},
                    {"name": "token", "type": "address", "internalType": "address"},
                    {"name": "to", "type": "address", "internalType": "address"},
                    {"name": "deadline", "type": "uint256", "internalType": "uint256"}
                ],
                "outputs": [],
                "stateMutability": "payable"
            },
            # protectBuy - for MON to token swaps with slippage protection
            {
                "type": "function",
                "name": "protectBuy",
                "inputs": [
                    {"name": "amountIn", "type": "uint256", "internalType": "uint256"},
                    {"name": "amountOutMin", "type": "uint256", "internalType": "uint256"},
                    {"name": "fee", "type": "uint256", "internalType": "uint256"},
                    {"name": "token", "type": "address", "internalType": "address"},
                    {"name": "to", "type": "address", "internalType": "address"},
                    {"name": "deadline", "type": "uint256", "internalType": "uint256"}
                ],
                "outputs": [],
                "stateMutability": "payable"
            },
            # sell - for token to MON swaps
            {
                "type": "function",
                "name": "sell",
                "inputs": [
                    {"name": "amountIn", "type": "uint256", "internalType": "uint256"},
                    {"name": "token", "type": "address", "internalType": "address"},
                    {"name": "to", "type": "address", "internalType": "address"},
                    {"name": "deadline", "type": "uint256", "internalType": "uint256"}
                ],
                "outputs": [],
                "stateMutability": "nonpayable"
            },
            # protectSell - for token to MON swaps with slippage protection
            {
                "type": "function",
                "name": "protectSell",
                "inputs": [
                    {"name": "amountIn", "type": "uint256", "internalType": "uint256"},
                    {"name": "amountOutMin", "type": "uint256", "internalType": "uint256"},
                    {"name": "token", "type": "address", "internalType": "address"},
                    {"name": "to", "type": "address", "internalType": "address"},
                    {"name": "deadline", "type": "uint256", "internalType": "uint256"}
                ],
                "outputs": [],
                "stateMutability": "nonpayable"
            },
            # getFeeConfig - for getting fee information
            {
                "type": "function",
                "name": "getFeeConfig",
                "inputs": [],
                "outputs": [
                    {"name": "denominator", "type": "uint256", "internalType": "uint256"},
                    {"name": "numerator", "type": "uint256", "internalType": "uint256"}
                ],
                "stateMutability": "view"
            }
        ]
        
        # NAD.fun doesn't use a factory contract
        self.factory_abi = None
        
        # Create contract instance
        self.router_contract = self.web3.eth.contract(
            address=self.router_address,
            abi=self.router_abi
        )
        
        # Get fee configuration
        try:
            self.fee_denominator, self.fee_numerator = self.router_contract.functions.getFeeConfig().call()
            logger.info(f"NAD.fun fee config: denominator={self.fee_denominator}, numerator={self.fee_numerator}")
        except Exception as e:
            logger.warning(f"Could not get NAD.fun fee config: {e}")
            # Default values if fee config can't be retrieved
            self.fee_denominator = 100
            self.fee_numerator = 1
    
    def calculate_fee(self, amount: int) -> int:
        """
        Calculate fee for NAD.fun transactions
        
        Args:
            amount: Transaction amount in wei
            
        Returns:
            Fee amount in wei
        """
        try:
            fee = (amount * self.fee_denominator) // self.fee_numerator
            return fee
        except Exception:
            # Fallback to 1% fee
            return amount // 100
    
    def get_amounts_out(
        self, 
        amount_in: int, 
        path: List[str]
    ) -> Tuple[List[int], float]:
        """
        Calculate the expected output amount for a swap on NAD.fun
        
        Args:
            amount_in: Amount of input token in wei
            path: Swap path of token addresses
        
        Returns:
            Tuple of (list of output amounts for each step, price impact percentage)
        """
        # NAD.fun doesn't have getAmountsOut function
        # We'll estimate based on fee structure
        try:
            logger.debug(f"Estimating output for {amount_in} input units")
            
            if len(path) != 2:
                logger.warning(f"NAD.fun only supports direct swaps, but path has {len(path)} steps")
                return [], 0.0
            
            # Calculate fee
            fee = self.calculate_fee(amount_in)
            
            # Estimate output (very rough estimation)
            # In a real system, this would be based on reserves in the pool
            if path[0].lower() == config.WRAPPED_MON_ADDRESS.lower():
                # MON to token - fee is taken from input
                estimated_input_after_fee = amount_in - fee
                # Assume 1:1 exchange rate for simplicity
                estimated_output = estimated_input_after_fee
            else:
                # Token to MON - fee is taken from output
                # Assume 1:1 exchange rate for simplicity
                estimated_output_before_fee = amount_in
                estimated_output = estimated_output_before_fee - self.calculate_fee(estimated_output_before_fee)
            
            logger.debug(f"Estimated output: {estimated_output}")
            
            # Return as array to match Uniswap-style return format
            return [amount_in, estimated_output], 0.05  # Fixed 5% price impact
            
        except Exception as e:
            logger.error(f"Error estimating amounts out on NAD.fun: {e}")
            logger.debug(traceback.format_exc())
            return [], 0.0
    
    def swap_mon_to_token(
        self, 
        token_symbol: str, 
        amount_mon: float,
        slippage: float = None
    ) -> Tuple[bool, Optional[HexBytes], Optional[str]]:
        """
        Swap MON to a specific token using NAD.fun
        
        Args:
            token_symbol: Token symbol to swap to
            amount_mon: Amount of MON to swap
            slippage: Slippage tolerance (default: from DEX config)
        
        Returns:
            Tuple of (success flag, transaction hash if available, error message if failed)
        """
        logger.info(f"Starting MON to {token_symbol} swap using NAD.fun")
        
        try:
            # Use default slippage if not specified
            if slippage is None:
                slippage = self.dex_config.recommended_slippage
            
            # Get token info
            token = self.token_manager.get_token_by_symbol(token_symbol)
            if not token:
                return False, None, f"Unknown token: {token_symbol}"
            
            token_address = token.address
            
            # Convert MON to wei
            amount_in_wei = self.to_wei(amount_mon, 'ether')
            
            # Calculate fee
            fee = self.calculate_fee(amount_in_wei)
            
            # Total amount needed (amount + fee)
            total_amount = amount_in_wei + fee
            
            # Verify MON balance
            if not self.verify_mon_balance(self.from_wei(total_amount, 'ether')):
                return False, None, f"Insufficient MON balance for swap (including fee)"
            
            # Calculate expected output
            expected_amounts, price_impact = self.get_amounts_out(amount_in_wei, [config.WRAPPED_MON_ADDRESS, token_address])
            
            # Check if we received valid amounts
            if not expected_amounts or len(expected_amounts) < 2:
                return False, None, f"Could not calculate expected output amount"
            
            expected_output = expected_amounts[-1]
            
            # Apply slippage tolerance
            min_amount_out = int(expected_output * (1 - slippage))
            
            # Enhanced logging
            logger.info(f"Swap parameters:")
            logger.info(f"Input: {amount_mon} MON ({amount_in_wei} wei)")
            logger.info(f"Fee: {self.from_wei(fee, 'ether')} MON ({fee} wei)")
            logger.info(f"Total: {self.from_wei(total_amount, 'ether')} MON ({total_amount} wei)")
            logger.info(f"Expected output: {expected_output} {token_symbol} (decimals: {token.decimals})")
            logger.info(f"Min output: {min_amount_out} {token_symbol} (slippage: {slippage*100}%)")
            
            # Prepare transaction
            deadline = int(time.time()) + config.TRANSACTION_DEADLINE
            
            # Build transaction for protectBuy
            tx = self.router_contract.functions.protectBuy(
                amount_in_wei,          # Amount in
                min_amount_out,         # Min amount out with slippage
                fee,                    # Fee amount
                token_address,          # Token address
                self.wallet_address,    # Recipient
                deadline                # Deadline
            ).build_transaction({
                'chainId': config.MONAD_CHAIN_ID,
                'gas': int(config.GAS_LIMIT_MON_TO_TOKEN * self.dex_config.gas_multiplier),
                'gasPrice': utils.estimate_gas_price(),
                'nonce': self.web3.eth.get_transaction_count(self.wallet_address),
                'from': self.wallet_address,
                'value': total_amount    # Amount + fee
            })
            
            # Sign and send transaction
            tx_hash, tx_receipt = utils.sign_and_send_transaction(
                self.web3, 
                tx, 
                self.private_key
            )
            
            logger.info(f"Swap successful: {amount_mon} MON to {token_symbol}")
            logger.info(f"Transaction hash: {tx_hash.hex()}")
            
            return True, tx_hash, None
            
        except Exception as e:
            error_msg = f"Error in MON to {token_symbol} swap on NAD.fun: {str(e)}"
            logger.error(error_msg)
            logger.debug(traceback.format_exc())
            return False, None, error_msg
    
    def swap_token_to_mon(
        self, 
        token_symbol: str, 
        amount_token: float,
        slippage: float = None
    ) -> Tuple[bool, Optional[HexBytes], Optional[str]]:
        """
        Swap a specific token back to MON using NAD.fun
        
        Args:
            token_symbol: Token symbol to swap from
            amount_token: Amount of token to swap
            slippage: Slippage tolerance (default: from DEX config)

from web3_utils import from_wei
from web3_utils import to_wei
        
        Returns:
            Tuple of (success flag, transaction hash if available, error message if failed)
        """
        logger.info(f"Starting {token_symbol} to MON swap using NAD.fun")
        
        try:
            # Use default slippage if not specified
            if slippage is None:
                slippage = self.dex_config.recommended_slippage
            
            # Get token info
            token = self.token_manager.get_token_by_symbol(token_symbol)
            if not token:
                return False, None, f"Unknown token: {token_symbol}"
            
            token_address = token.address
            
            # Verify token balance
            if not self.verify_token_balance(token_symbol, amount_token):
                return False, None, f"Insufficient {token_symbol} balance for swap"
            
            # Convert token amount to smallest unit
            amount_in_wei = int(amount_token * (10 ** token.decimals))
            
            # Calculate expected output
            expected_amounts, price_impact = self.get_amounts_out(amount_in_wei, [token_address, config.WRAPPED_MON_ADDRESS])
            
            # Check if we received valid amounts
            if not expected_amounts or len(expected_amounts) < 2:
                return False, None, f"Could not calculate expected output amount"
            
            expected_output = expected_amounts[-1]
            
            # Apply slippage tolerance
            min_amount_out = int(expected_output * (1 - slippage))
            
            # Enhanced logging
            logger.info(f"Swap parameters:")
            logger.info(f"Input: {amount_token} {token_symbol} ({amount_in_wei} smallest units)")
            logger.info(f"Expected output: {self.from_wei(expected_output, 'ether')} MON")
            logger.info(f"Min output: {self.from_wei(min_amount_out, 'ether')} MON (slippage: {slippage*100}%)")
            
            # First approve router to spend tokens
            approve_success, error = self.approve_token(token_address, amount_in_wei)
            if not approve_success:
                return False, None, f"Token approval failed: {error}"
            
            # Prepare transaction
            deadline = int(time.time()) + config.TRANSACTION_DEADLINE
            
            # Get updated nonce after approval
            nonce = self.web3.eth.get_transaction_count(self.wallet_address)
            
            # Build transaction for protectSell
            tx = self.router_contract.functions.protectSell(
                amount_in_wei,          # Amount of token to swap
                min_amount_out,         # Min MON to receive with slippage
                token_address,          # Token address
                self.wallet_address,    # Recipient
                deadline                # Deadline
            ).build_transaction({
                'chainId': config.MONAD_CHAIN_ID,
                'gas': int(config.GAS_LIMIT_TOKEN_TO_MON * self.dex_config.gas_multiplier),
                'gasPrice': utils.estimate_gas_price(),
                'nonce': nonce,
                'from': self.wallet_address,
                'value': 0  # Not sending MON with this transaction
            })
            
            # Sign and send transaction
            tx_hash, tx_receipt = utils.sign_and_send_transaction(
                self.web3, 
                tx, 
                self.private_key
            )
            
            logger.info(f"Swap successful: {amount_token} {token_symbol} to MON")
            logger.info(f"Transaction hash: {tx_hash.hex()}")
            
            return True, tx_hash, None
            
        except Exception as e:
            error_msg = f"Error in {token_symbol} to MON swap on NAD.fun: {str(e)}"
            logger.error(error_msg)
            logger.debug(traceback.format_exc())
            return False, None, error_msg