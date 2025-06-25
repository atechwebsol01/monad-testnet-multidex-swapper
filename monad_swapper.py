#!/usr/bin/env python3
"""
Monad Testnet Multi-DEX Swapper V2.0
Main entry point for the application
"""
import os
import sys
import argparse
import logging
from web3 import Web3

import config
import utils
from wallet_manager import WalletManager
from token_manager import TokenManager
from dex_factory import DEXFactory
from ui import SwapperUI

def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(description="Monad Testnet Multi-DEX Swapper")
    
    parser.add_argument(
        "--wallet-file",
        help="Path to wallet configuration file (JSON or CSV)",
        default=os.getenv("WALLET_FILE")
    )
    
    parser.add_argument(
        "--rpc",
        help="Monad Testnet RPC endpoint",
        default=config.MONAD_TESTNET_RPC
    )
    
    parser.add_argument(
        "--log-level",
        help="Logging level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default=config.LOG_LEVEL
    )
    
    parser.add_argument(
        "--dex",
        help="Default DEX to use",
        choices=list(config.DEX_CONFIGS.keys()),
        default="uniswap"
    )
    
    return parser.parse_args()

def main():
    """Main entry point"""
    # Parse command line arguments
    args = parse_arguments()
    
    # Set up logging
    utils.setup_logging(log_level=args.log_level)
    logger = logging.getLogger("main")
    
    try:
        # Banner
        print(config.BANNER)
        print("Initializing Monad Testnet Multi-DEX Swapper V2.0...")
        
        # Create Web3 instance
        logger.info(f"Connecting to Monad Testnet at {args.rpc}")
        web3 = utils.get_web3()
        
        # Initialize wallet manager
        logger.info("Initializing wallet manager")
        wallet_manager = WalletManager(web3, args.wallet_file)
        
        # Check if we have wallets
        if not wallet_manager.wallets:
            print("No wallets configured! Please set up your wallet first.")
            print("You can use a .env file with PRIVATE_KEY and MONAD_WALLET_ADDRESS")
            print("or create a wallets.json or wallets.csv file.")
            print("\nExiting...")
            return 1
        
        # Get initial wallet
        wallet = wallet_manager.get_next_wallet()
        if not wallet:
            print("No active wallets available! Please activate at least one wallet.")
            print("\nExiting...")
            return 1
        
        # Initialize token manager with initial wallet
        logger.info("Initializing token manager")
        token_manager = TokenManager(web3, wallet.address)
        
        # Initialize DEX factory
        logger.info("Initializing DEX factory")
        dex_factory = DEXFactory(
            web3=web3,
            wallet_address=wallet.address,
            private_key=wallet.private_key,
            token_manager=token_manager
        )
        
        # Create DEX instance for the selected DEX
        initial_dex = dex_factory.create_dex(args.dex)
        if not initial_dex:
            print(f"Failed to initialize DEX: {args.dex}")
            print(f"Falling back to Uniswap...")
            initial_dex = dex_factory.create_dex("uniswap")
            if not initial_dex:
                print("Failed to initialize any DEX. Check your RPC connection.")
                print("\nExiting...")
                return 1
        
        # Discover tokens
        print("Discovering tokens (this may take a moment)...")
        token_manager.discover_tokens()
        print(f"Found {len(token_manager.tokens)} tokens.")
        
        # Create UI
        logger.info("Initializing user interface")
        ui = SwapperUI(
            web3=web3,
            wallet_manager=wallet_manager,
            token_manager=token_manager,
            dex_factory=dex_factory
        )
        
        # Run main menu
        print("\nStarting user interface...")
        ui.main_menu()
        
        print("Thank you for using Monad Testnet Multi-DEX Swapper!")
        return 0
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user. Exiting...")
        return 0
        
    except Exception as e:
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        print(f"\nAn error occurred: {e}")
        print("Check the log file for details.")
        return 1

if __name__ == "__main__":
    sys.exit(main())