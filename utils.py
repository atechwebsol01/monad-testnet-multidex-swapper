"""
Utility functions for Monad Testnet Swapper
Includes gas price estimation, transaction utilities, and general helpers
"""
import os
import time
import random
import logging
import json
from typing import Dict, Any, Optional, Union, Tuple, List, Callable
from web3 import Web3
from web3.types import TxParams, TxReceipt, Wei, HexBytes
import config

logger = logging.getLogger("utils")

# Set up a global Web3 instance that can be reused
w3: Optional[Web3] = None

def get_web3() -> Web3:
    """
    Get or create a Web3 instance
    
    Returns:
        Web3 instance connected to Monad Testnet
    """
    global w3
    if w3 is None:
        w3 = Web3(Web3.HTTPProvider(config.MONAD_TESTNET_RPC))
        
        # Check connection - compatible with older web3.py versions
        try:
            # For newer web3 versions
            if hasattr(w3, 'is_connected') and callable(w3.is_connected):
                connected = w3.is_connected()
            else:
                # For older web3 versions - just try to get the block number
                w3.eth.get_block_number()
                connected = True
                
            if not connected:
                raise ConnectionError(f"Failed to connect to Monad Testnet at {config.MONAD_TESTNET_RPC}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Monad Testnet: {e}")
        
        # Check chain ID
        try:
            chain_id = w3.eth.chain_id
            if chain_id != config.MONAD_CHAIN_ID:
                raise ValueError(f"Connected to wrong chain. Expected {config.MONAD_CHAIN_ID}, got {chain_id}")
            
            logger.info(f"Connected to Monad Testnet (Chain ID: {chain_id})")
        except Exception as e:
            # Try an alternative approach for older web3 versions
            try:
                chain_id = int(w3.eth.chain_id, 16) if isinstance(w3.eth.chain_id, str) else w3.eth.chain_id
                if chain_id != config.MONAD_CHAIN_ID:
                    raise ValueError(f"Connected to wrong chain. Expected {config.MONAD_CHAIN_ID}, got {chain_id}")
                
                logger.info(f"Connected to Monad Testnet (Chain ID: {chain_id})")
            except Exception as inner_e:
                raise ConnectionError(f"Failed to validate chain ID: {inner_e}. Original error: {e}")
        
    return w3

def estimate_gas_price() -> int:
    """
    Estimate an appropriate gas price for Monad Testnet
    Uses a fallback strategy with boosted default price if estimation fails
    
    Returns:
        Gas price in wei
    """
    w3 = get_web3()
    
    try:
        # Try to get current gas price from the network
        gas_price = w3.eth.gas_price
        
        # Apply some boosting to ensure transaction goes through
        gas_price = int(gas_price * config.GAS_PRICE_BOOST)
        
        # Ensure within min/max bounds
        min_price = w3.to_wei(config.MIN_GAS_PRICE_GWEI, 'gwei')
        max_price = w3.to_wei(config.MAX_GAS_PRICE_GWEI, 'gwei')
        
        if gas_price < min_price:
            gas_price = min_price
        elif gas_price > max_price:
            gas_price = max_price
            
        logger.debug(f"Estimated gas price: {w3.from_wei(gas_price, 'gwei')} gwei")
        return gas_price
        
    except Exception as e:
        logger.warning(f"Failed to estimate gas price: {e}")
        
        # Fallback to default gas price
        default_price = w3.to_wei(config.DEFAULT_GAS_PRICE_GWEI, 'gwei')
        logger.debug(f"Using default gas price: {config.DEFAULT_GAS_PRICE_GWEI} gwei")
        return default_price

def random_delay(min_sec: float = None, max_sec: float = None) -> None:
    """
    Wait for a random amount of time
    
    Args:
        min_sec: Minimum seconds to wait (default: MIN_DELAY_BETWEEN_TXS)
        max_sec: Maximum seconds to wait (default: MAX_DELAY_BETWEEN_TXS)
    """
    if min_sec is None:
        min_sec = config.MIN_DELAY_BETWEEN_TXS
    if max_sec is None:
        max_sec = config.MAX_DELAY_BETWEEN_TXS
        
    delay = random.uniform(min_sec, max_sec)
    logger.info(f"Waiting for {delay:.2f} seconds...")
    time.sleep(delay)

def sign_and_send_transaction(
    w3: Web3, 
    transaction: Dict[str, Any], 
    private_key: str, 
    retry_count: int = 0
) -> Tuple[HexBytes, TxReceipt]:
    """
    Sign and send a transaction with retry logic
    
    Args:
        w3: Web3 instance
        transaction: Transaction parameters
        private_key: Private key to sign with
        retry_count: Current retry attempt (for recursive retries)
        
    Returns:
        Tuple of (transaction hash, transaction receipt)
        
    Raises:
        Exception: If the transaction fails after all retries
    """
    if retry_count >= config.MAX_RETRIES:
        raise Exception(f"Transaction failed after {config.MAX_RETRIES} attempts")
        
    try:
        # Sign transaction
        signed_tx = w3.eth.account.sign_transaction(transaction, private_key)
        
        # Send transaction
        tx_hash = w3.eth.send_raw_transaction(signed_tx.rawTransaction)
        logger.info(f"Transaction sent: {tx_hash.hex()}")
        
        # Wait for receipt with timeout
        try:
            tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            
            # Check status
            if tx_receipt['status'] != 1:
                raise Exception(f"Transaction failed with status: {tx_receipt['status']}")
                
            logger.info(f"Transaction successful: {tx_hash.hex()}")
            return tx_hash, tx_receipt
            
        except Exception as wait_error:
            logger.warning(f"Error waiting for transaction: {wait_error}")
            
            # Check if transaction is still pending
            tx_status = get_transaction_status(w3, tx_hash.hex())
            if tx_status == 'pending':
                logger.info(f"Transaction {tx_hash.hex()} is still pending, waiting longer...")
                time.sleep(10)  # Wait a bit longer
                try:
                    tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
                    if tx_receipt['status'] == 1:
                        logger.info(f"Transaction successful on extended wait: {tx_hash.hex()}")
                        return tx_hash, tx_receipt
                except Exception:
                    pass
            
            # If we reach here, we need to retry
            raise Exception(f"Transaction may have failed: {wait_error}")
            
    except Exception as e:
        logger.warning(f"Transaction error (attempt {retry_count+1}/{config.MAX_RETRIES}): {e}")
        
        # Wait before retry
        time.sleep(config.RETRY_DELAY * (retry_count + 1))
        
        # Update nonce and gas price for retry
        if 'nonce' in transaction:
            transaction['nonce'] = w3.eth.get_transaction_count(transaction['from'])
        
        # Increase gas price by 10% for better chances
        if 'gasPrice' in transaction:
            transaction['gasPrice'] = int(transaction['gasPrice'] * 1.1)
        
        # Recursive retry
        return sign_and_send_transaction(w3, transaction, private_key, retry_count + 1)

def get_transaction_status(w3: Web3, tx_hash: str) -> str:
    """
    Get the status of a transaction
    
    Args:
        w3: Web3 instance
        tx_hash: Transaction hash
        
    Returns:
        Status string ('pending', 'success', 'failed', or 'not_found')
    """
    try:
        # Try to get transaction
        tx = w3.eth.get_transaction(tx_hash)
        
        # If transaction has no block number, it's pending
        if tx.blockNumber is None:
            return 'pending'
            
        # If we have a blockNumber, check receipt status
        receipt = w3.eth.get_transaction_receipt(tx_hash)
        if receipt['status'] == 1:
            return 'success'
        else:
            return 'failed'
            
    except Exception:
        # Transaction not found
        return 'not_found'

def format_amount_with_decimals(amount: Union[int, float], decimals: int) -> str:
    """
    Format a token amount with the correct number of decimals
    
    Args:
        amount: Amount in smallest unit
        decimals: Number of decimals for the token
        
    Returns:
        Formatted string with correct decimal places
    """
    # Convert to float with correct decimals
    formatted = amount / (10 ** decimals)
    
    # Format with appropriate number of decimal places
    if formatted < 0.000001:
        return f"{formatted:.10f}"
    elif formatted < 0.001:
        return f"{formatted:.8f}"
    elif formatted < 1:
        return f"{formatted:.6f}"
    else:
        return f"{formatted:.4f}"

def get_explorer_url(tx_hash: str) -> str:
    """
    Get the Monad explorer URL for a transaction
    
    Args:
        tx_hash: Transaction hash
        
    Returns:
        Explorer URL
    """
    return f"{config.MONAD_EXPLORER}/tx/{tx_hash}"

def format_wallet_address(address: str) -> str:
    """
    Format a wallet address for display (shortened)
    
    Args:
        address: Full wallet address
        
    Returns:
        Shortened address (0x1234...5678)
    """
    if not address:
        return ""
    return f"{address[:6]}...{address[-4:]}"

def calculate_price_impact(amount_in: int, amount_out: int, decimals_in: int, decimals_out: int) -> float:
    """
    Calculate the price impact of a swap
    
    Args:
        amount_in: Input amount in smallest unit
        amount_out: Output amount in smallest unit
        decimals_in: Decimals of input token
        decimals_out: Decimals of output token
        
    Returns:
        Price impact as a percentage (0-100)
    """
    # Convert to float with correct decimals
    amount_in_float = amount_in / (10 ** decimals_in)
    amount_out_float = amount_out / (10 ** decimals_out)
    
    # Avoid division by zero
    if amount_in_float == 0 or amount_out_float == 0:
        return 0
    
    # Calculate price impact
    # This is a simplified calculation - more accurate calculations would 
    # consider the actual pool reserves and exchange rate
    expected_rate = 1.0  # Placeholder - would need token prices for real calculation
    actual_rate = amount_out_float / amount_in_float
    
    # Calculate impact as percentage
    impact = abs((actual_rate - expected_rate) / expected_rate) * 100
    
    # Cap at 100%
    return min(impact, 100.0)

def get_optimal_slippage(price_impact: float) -> float:
    """
    Calculate optimal slippage based on price impact
    
    Args:
        price_impact: Price impact percentage
        
    Returns:
        Recommended slippage percentage
    """
    # Base slippage is default
    slippage = config.DEFAULT_SLIPPAGE
    
    # Adjust based on price impact
    if price_impact < 0.1:
        # Very low impact, can use low slippage
        slippage = config.LOW_SLIPPAGE
    elif price_impact > 5.0:
        # High impact, need higher slippage
        slippage = config.HIGH_SLIPPAGE
    
    return slippage

def save_json(data: Any, filename: str) -> None:
    """
    Save data as JSON to file
    
    Args:
        data: Data to save
        filename: File path
    """
    try:
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4)
        logger.debug(f"Data saved to {filename}")
    except Exception as e:
        logger.error(f"Failed to save data to {filename}: {e}")

def load_json(filename: str) -> Any:
    """
    Load JSON data from file
    
    Args:
        filename: File path
        
    Returns:
        Loaded data or None if file doesn't exist
    """
    try:
        if not os.path.exists(filename):
            return None
            
        with open(filename, 'r') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Failed to load data from {filename}: {e}")
        return None

def setup_logging(log_file: str = None, log_level: str = None) -> None:
    """
    Set up logging configuration
    
    Args:
        log_file: Log file path (default: config.LOG_FILE)
        log_level: Log level (default: config.LOG_LEVEL)
    """
    import logging.handlers
    
    if log_file is None:
        log_file = config.LOG_FILE
    
    if log_level is None:
        log_level = config.LOG_LEVEL
    
    # Convert string level to logging constant
    level = getattr(logging, log_level.upper())
    
    # Configure root logger
    logging.basicConfig(
        level=level,
        format=config.LOG_FORMAT,
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    
    # Set lower level for web3 and urllib3 to reduce noise
    logging.getLogger("web3").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)