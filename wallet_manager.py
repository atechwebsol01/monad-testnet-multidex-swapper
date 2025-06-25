"""
Wallet management module for Monad Testnet Swapper
Handles wallet loading, rotation, and balance tracking
"""
import os
import json
import csv
import time
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict
from web3 import Web3
from dotenv import load_dotenv
from web3_utils import to_checksum_address, from_wei, to_wei
import config

logger = logging.getLogger("wallet_manager")

@dataclass
class WalletConfig:
    """Wallet configuration dataclass"""
    address: str
    private_key: str
    active: bool = True
    last_used: float = 0
    transaction_count: int = 0
    balance: float = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        result = asdict(self)
        # For security, mask the private key in logs/output
        result["private_key"] = result["private_key"][:6] + "..." + result["private_key"][-4:]
        return result

class WalletManager:
    """Handles wallet loading, rotation, and balance tracking"""
    
    def __init__(self, web3: Web3, wallets_file: Optional[str] = None):
        """
        Initialize the wallet manager
        
        Args:
            web3: Web3 instance
            wallets_file: Path to the wallets CSV/JSON file
        """
        self.web3 = web3
        self.wallets: List[WalletConfig] = []
        self.current_index = 0
        
        # Load wallets from file or environment
        if wallets_file and os.path.exists(wallets_file):
            self.load_wallets_from_file(wallets_file)
        else:
            # Fallback to .env wallet
            self.load_wallet_from_env()
            
        # Validate we have at least one wallet
        if not self.wallets:
            raise ValueError("No wallets configured. Please add wallets to your configuration.")
            
        logger.info(f"Loaded {len(self.wallets)} wallets")
        
        # Get initial balances for all wallets
        self.update_all_balances()
    
    def load_wallets_from_file(self, filename: str) -> None:
        """
        Load multiple wallets from a file (CSV or JSON)
        
        Args:
            filename: Path to the wallet configuration file
        """
        _, ext = os.path.splitext(filename)
        
        if ext.lower() == '.csv':
            self._load_from_csv(filename)
        elif ext.lower() == '.json':
            self._load_from_json(filename)
        else:
            raise ValueError(f"Unsupported wallet file format: {ext}")
    
    def _load_from_csv(self, filename: str) -> None:
        """Load wallets from CSV file"""
        with open(filename, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if 'address' in row and 'private_key' in row:
                    wallet = WalletConfig(
                        address=row['address'],
                        private_key=row['private_key'],
                        active=row.get('active', '1') == '1'
                    )
                    self.wallets.append(wallet)
    
    def _load_from_json(self, filename: str) -> None:
        """Load wallets from JSON file"""
        with open(filename, 'r') as f:
            data = json.load(f)
            if isinstance(data, list):
                for wallet_data in data:
                    if 'address' in wallet_data and 'private_key' in wallet_data:
                        wallet = WalletConfig(
                            address=wallet_data['address'],
                            private_key=wallet_data['private_key'],
                            active=wallet_data.get('active', True)
                        )
                        self.wallets.append(wallet)
    
    def load_wallet_from_env(self) -> None:
        """Load a single wallet from environment variables"""
        load_dotenv()
        
        address = os.getenv(config.WALLET_ADDRESS_ENV_VAR)
        private_key = os.getenv(config.PRIVATE_KEY_ENV_VAR)
        
        if address and private_key:
            wallet = WalletConfig(
                address=address,
                private_key=private_key
            )
            self.wallets.append(wallet)
        else:
            logger.warning("No wallet found in environment variables")
    
    def get_next_wallet(self) -> Optional[WalletConfig]:
        """
        Get the next available wallet using round-robin selection
        
        Returns:
            The next wallet or None if no active wallets available
        """
        if not self.wallets:
            return None
            
        # Filter to only active wallets
        active_wallets = [w for w in self.wallets if w.active]
        if not active_wallets:
            return None
            
        # Use round-robin selection
        wallet = active_wallets[self.current_index % len(active_wallets)]
        self.current_index += 1
        
        return wallet
    
    def update_all_balances(self) -> None:
        """Update balances for all wallets"""
        for wallet in self.wallets:
            try:
                balance_wei = self.web3.eth.get_balance(to_checksum_address(wallet.address))
                wallet.balance = from_wei(balance_wei, 'ether')
                logger.debug(f"Updated balance for {wallet.address}: {wallet.balance} MON")
            except Exception as e:
                logger.error(f"Error getting balance for {wallet.address}: {e}")
    
    def update_wallet_balance(self, address: str) -> float:
        """
        Update the balance for a specific wallet
        
        Args:
            address: Wallet address to update
            
        Returns:
            Updated balance in MON
        """
        try:
            address_cs = to_checksum_address(address)
            balance_wei = self.web3.eth.get_balance(address_cs)
            balance_mon = from_wei(balance_wei, 'ether')
            
            for wallet in self.wallets:
                if wallet.address.lower() == address.lower():
                    wallet.balance = balance_mon
                    break
                    
            return balance_mon
        except Exception as e:
            logger.error(f"Error updating wallet balance for {address}: {e}")
            return 0
    
    def increment_wallet_usage(self, address: str) -> None:
        """
        Increment the usage counter for a wallet
        
        Args:
            address: Wallet address to update
        """
        for wallet in self.wallets:
            if wallet.address.lower() == address.lower():
                wallet.transaction_count += 1
                wallet.last_used = time.time()
                break
    
    def get_wallet_status(self) -> List[Dict[str, Any]]:
        """
        Get status information about all wallets
        
        Returns:
            List of wallet status dictionaries
        """
        return [{
            'address': w.address,
            'active': w.active,
            'transactions': w.transaction_count,
            'balance': w.balance,
            'last_used': w.last_used
        } for w in self.wallets]
    
    def get_wallet_by_address(self, address: str) -> Optional[WalletConfig]:
        """
        Get a wallet by its address
        
        Args:
            address: Wallet address to find
            
        Returns:
            WalletConfig if found, None otherwise
        """
        for wallet in self.wallets:
            if wallet.address.lower() == address.lower():
                return wallet
        return None
    
    def set_wallet_active(self, address: str, active: bool) -> bool:
        """
        Set a wallet's active status
        
        Args:
            address: Wallet address to update
            active: New active status
            
        Returns:
            True if wallet was found and updated, False otherwise
        """
        for wallet in self.wallets:
            if wallet.address.lower() == address.lower():
                wallet.active = active
                return True
        return False
    
    def get_active_wallets_with_min_balance(self, min_balance: float) -> List[WalletConfig]:
        """
        Get all active wallets with at least the minimum balance
        
        Args:
            min_balance: Minimum balance in MON
            
        Returns:
            List of wallets meeting the criteria
        """
        # First update all balances to get current values
        self.update_all_balances()
        
        # Return wallets with sufficient balance
        return [w for w in self.wallets if w.active and w.balance >= min_balance]