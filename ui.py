"""
Terminal user interface for Monad Testnet Swapper
"""
import os
import time
import json
import logging
import datetime
from typing import Dict, List, Any, Optional, Tuple, Callable
import webbrowser
import traceback

import config
import utils
from wallet_manager import WalletManager, WalletConfig
from token_manager import TokenManager, TokenInfo
from dexes.base_dex import BaseDEX
from dex_factory import DEXFactory

logger = logging.getLogger("ui")

class SwapperUI:
    """Terminal user interface for Monad Testnet Swapper"""
    
    def __init__(self, web3, wallet_manager, token_manager, dex_factory):
        """
        Initialize the UI
        
        Args:
            web3: Web3 instance
            wallet_manager: Wallet manager instance
            token_manager: Token manager instance
            dex_factory: DEX factory instance
        """
        self.web3 = web3
        self.wallet_manager = wallet_manager
        self.token_manager = token_manager
        self.dex_factory = dex_factory
        
        # Current wallet
        self.current_wallet = None
        
        # Current DEX
        self.current_dex_key = "uniswap"
        self.current_dex = None
        
        # Set initial wallet
        self._set_initial_wallet()
        
        # Initialize current DEX
        self._set_dex(self.current_dex_key)
    
    def _set_initial_wallet(self):
        """Set the initial wallet from the wallet manager"""
        wallet = self.wallet_manager.get_next_wallet()
        if wallet:
            self.current_wallet = wallet
            logger.info(f"Set initial wallet: {wallet.address}")
        else:
            logger.error("No active wallet available")
            raise ValueError("No active wallet available")
    
    def _set_dex(self, dex_key):
        """
        Set the current DEX
        
        Args:
            dex_key: DEX key to set
        
        Returns:
            True if successful, False otherwise
        """
        dex = self.dex_factory.create_dex(dex_key)
        if dex:
            self.current_dex = dex
            self.current_dex_key = dex_key
            logger.info(f"Set current DEX: {dex_key}")
            return True
        else:
            logger.warning(f"Failed to set DEX: {dex_key}")
            return False
    
    def _rotate_wallet(self):
        """
        Rotate to the next available wallet
        
        Returns:
            True if successful, False otherwise
        """
        wallet = self.wallet_manager.get_next_wallet()
        if wallet:
            old_address = self.current_wallet.address
            self.current_wallet = wallet
            
            # Update DEX instances with new wallet
            for dex_key, dex in self.dex_factory.dex_instances.items():
                dex.wallet_address = self.to_checksum_address(wallet.address)
                dex.private_key = wallet.private_key
            
            logger.info(f"Rotated wallet from {old_address} to {wallet.address}")
            return True
        else:
            logger.warning("No other active wallet available")
            return False
    
    def _format_mon_balance(self, balance):
        """Format MON balance for display"""
        return f"{balance:.6f} MON"
    
    def _format_token_balance(self, token):
        """Format token balance for display"""
        if not token:
            return "0"
        return f"{token.balance:.6f} {token.symbol}"
    
    def display_banner(self):
        """Display the application banner"""
        os.system('cls' if os.name == 'nt' else 'clear')
        print(config.BANNER)
        print(f"Current time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Connected to Monad Testnet (Chain ID: {config.MONAD_CHAIN_ID})")
        print("-" * 70)
    
    def display_wallet_info(self):
        """Display current wallet information"""
        if not self.current_wallet:
            print("No wallet selected")
            return
        
        # Update balance
        balance = self.current_dex.get_mon_balance()
        
        print(f"Current wallet: {self.current_wallet.address}")
        print(f"Balance: {self._format_mon_balance(balance)}")
        print(f"Transactions: {self.current_wallet.transaction_count}")
        print("-" * 70)
    
    def display_dex_info(self):
        """Display current DEX information"""
        if not self.current_dex:
            print("No DEX selected")
            return
        
        dex_config = config.DEX_CONFIGS[self.current_dex_key]
        print(f"Current DEX: {dex_config.name}")
        print(f"Router address: {dex_config.router_address}")
        print(f"Recommended slippage: {dex_config.recommended_slippage * 100}%")
        print("-" * 70)
    
    def list_available_dexes(self):
        """List all available DEXes with success rates"""
        success_rates = self.dex_factory.get_dex_success_rates()
        
        print("\nAvailable DEXes:")
        print("-" * 70)
        print(f"{'#':<3} {'Name':<20} {'Success Rate':<15} {'Current':<10}")
        print("-" * 70)
        
        for i, (dex_key, dex_config) in enumerate(config.DEX_CONFIGS.items(), 1):
            success_rate = success_rates.get(dex_key, 0.5)
            current = "→" if dex_key == self.current_dex_key else ""
            print(f"{i:<3} {dex_config.name:<20} {success_rate*100:.1f}%{' ':>8} {current:<10}")
    
    def list_available_tokens(self, show_balances=True):
        """
        List all available tokens
        
        Args:
            show_balances: Whether to show token balances
        """
        # First update all balances if needed
        if show_balances:
            self.token_manager.update_all_balances()
        
        # Get tokens with liquidity for current DEX
        potential_tokens = self.token_manager.get_potential_swap_tokens(
            config.DEX_CONFIGS[self.current_dex_key]
        )
        
        # Separate priority tokens
        priority_tokens = [t for t in potential_tokens if t in config.PRIORITY_TOKENS]
        other_tokens = [t for t in potential_tokens if t not in priority_tokens]
        
        # Sort tokens
        priority_tokens.sort()
        other_tokens.sort()
        
        # Create display groups
        display_tokens = []
        
        # First add priority tokens
        for symbol in priority_tokens:
            token = self.token_manager.get_token_by_symbol(symbol)
            if token:
                display_tokens.append((symbol, token, True))  # True = priority
        
        # Then add other tokens
        for symbol in other_tokens:
            token = self.token_manager.get_token_by_symbol(symbol)
            if token:
                display_tokens.append((symbol, token, False))  # False = not priority
        
        # Display header
        print("\nAvailable tokens:")
        print("-" * 70)
        if show_balances:
            print(f"{'#':<3} {'Symbol':<10} {'Priority':<10} {'Balance':<20} {'Address':<42}")
        else:
            print(f"{'#':<3} {'Symbol':<10} {'Priority':<10} {'Address':<42}")
        print("-" * 70)
        
        # Display tokens
        for i, (symbol, token, is_priority) in enumerate(display_tokens, 1):
            priority_mark = "★" if is_priority else ""
            if show_balances:
                print(f"{i:<3} {symbol:<10} {priority_mark:<10} {token.balance:<20.6f} {token.address}")
            else:
                print(f"{i:<3} {symbol:<10} {priority_mark:<10} {token.address}")
        
        # Return the list for selection
        return display_tokens
    
    def list_all_wallets(self):
        """List all available wallets"""
        wallet_status = self.wallet_manager.get_wallet_status()
        
        print("\nWallet Status:")
        print("-" * 70)
        print(f"{'#':<3} {'Status':<10} {'Balance':<15} {'Txs':<5} {'Address':<42}")
        print("-" * 70)
        
        for i, wallet in enumerate(wallet_status, 1):
            status = "ACTIVE" if wallet['active'] else "INACTIVE"
            current = "→ " if wallet['address'] == self.current_wallet.address else "  "
            print(f"{current}{i:<2} {status:<10} {wallet['balance']:<15.6f} {wallet['transactions']:<5} {wallet['address']}")
    
    def select_token_menu(self):
        """
        Display token selection menu
        
        Returns:
            Selected token symbol or None if cancelled
        """
        # Display tokens with numbers
        display_tokens = self.list_available_tokens()
        
        # Add option to go back
        print(f"{len(display_tokens)+1}. Back to main menu")
        
        while True:
            try:
                selection = input(f"\nSelect token (1-{len(display_tokens)}) or {len(display_tokens)+1} to go back: ")
                
                # Check if user wants to go back
                if selection == str(len(display_tokens) + 1):
                    return None
                    
                token_idx = int(selection) - 1
                
                if token_idx < 0 or token_idx >= len(display_tokens):
                    print(f"Invalid selection. Please enter a number between 1 and {len(display_tokens)+1}.")
                    continue
                    
                selected_symbol = display_tokens[token_idx][0]
                return selected_symbol
                
            except ValueError:
                print("Please enter a valid number.")
                continue
    
    def select_dex_menu(self):
        """
        Display DEX selection menu
        
        Returns:
            Selected DEX key or None if cancelled
        """
        self.list_available_dexes()
        
        # Add option to go back
        print(f"{len(config.DEX_CONFIGS)+1}. Back to main menu")
        
        while True:
            try:
                selection = input(f"\nSelect DEX (1-{len(config.DEX_CONFIGS)}) or {len(config.DEX_CONFIGS)+1} to go back: ")
                
                # Check if user wants to go back
                if selection == str(len(config.DEX_CONFIGS) + 1):
                    return None
                    
                dex_idx = int(selection) - 1
                
                if dex_idx < 0 or dex_idx >= len(config.DEX_CONFIGS):
                    print(f"Invalid selection. Please enter a number between 1 and {len(config.DEX_CONFIGS)+1}.")
                    continue
                    
                dex_key = list(config.DEX_CONFIGS.keys())[dex_idx]
                return dex_key
                
            except ValueError:
                print("Please enter a valid number.")
                continue
    
    def get_amount_input(self, token_symbol=None, max_amount=None, prompt=None):
        """
        Get amount input from user
        
        Args:
            token_symbol: Token symbol (None for MON)
            max_amount: Maximum amount allowed
            prompt: Custom prompt
            
        Returns:
            Amount as float or None if cancelled
        """
        symbol = token_symbol if token_symbol else "MON"
        
        if not prompt:
            if max_amount:
                prompt = f"Amount of {symbol} (max {max_amount:.6f}, or 'back' to cancel): "
            else:
                prompt = f"Amount of {symbol} (or 'back' to cancel): "
        
        while True:
            try:
                amount_str = input(prompt)
                
                if amount_str.lower() == 'back':
                    return None
                
                amount = float(amount_str)
                
                if amount <= 0:
                    print(f"Amount must be greater than 0.")
                    continue
                    
                if max_amount and amount > max_amount:
                    print(f"Amount exceeds maximum of {max_amount:.6f} {symbol}.")
                    continue
                    
                return amount
                
            except ValueError:
                print("Please enter a valid number.")
                continue
    
    def confirm_operation(self, message="Do you want to proceed?"):
        """
        Get confirmation from user

from web3_utils import to_checksum_address
        
        Args:
            message: Confirmation message
            
        Returns:
            True if confirmed, False otherwise
        """
        confirm = input(f"\n{message} (y/n): ").lower()
        return confirm == 'y'
    
    def show_transaction_result(self, success, tx_hash=None, error=None):
        """
        Display transaction result
        
        Args:
            success: Whether the transaction was successful
            tx_hash: Transaction hash (if successful)
            error: Error message (if failed)
        """
        if success:
            print("\n✅ Transaction successful!")
            if tx_hash:
                tx_url = utils.get_explorer_url(tx_hash)
                print(f"Transaction hash: {tx_hash}")
                print(f"View on explorer: {tx_url}")
                
                # Ask if user wants to open in browser
                if self.confirm_operation("Open transaction in browser?"):
                    try:
                        webbrowser.open(tx_url)
                    except Exception:
                        print("Could not open browser")
        else:
            print("\n❌ Transaction failed!")
            if error:
                print(f"Error: {error}")
    
    def show_swap_result(self, result):
        """
        Display swap result details
        
        Args:
            result: Swap result dictionary
        """
        print("\nSwap Result:")
        print("-" * 70)
        print(f"Token: {result['token']}")
        print(f"DEX: {result['dex']}")
        print(f"Original amount: {result['original_amount']:.6f} MON")
        print(f"Final amount: {result['final_amount']:.6f} MON")
        
        if result['success']:
            if result['net_change'] >= 0:
                print(f"Net change: +{result['net_change']:.6f} MON")
            else:
                print(f"Net change: {result['net_change']:.6f} MON")
        else:
            print(f"Status: Failed")
            if 'error' in result:
                print(f"Error: {result['error']}")
        
        print(f"Time taken: {result['time_taken']:.2f} seconds")
        
        # Show transaction details
        if result['swap_to_token']['tx_hash']:
            print(f"\nMON → Token Transaction: {result['swap_to_token']['tx_hash']}")
        
        if result['swap_to_mon']['tx_hash']:
            print(f"Token → MON Transaction: {result['swap_to_mon']['tx_hash']}")
    
    def show_random_swaps_results(self, results):
        """
        Display random swaps results
        
        Args:
            results: Random swaps results dictionary
        """
        print("\nRandom Swaps Results:")
        print("-" * 70)
        print(f"DEX: {results['dex']}")
        print(f"Total swaps attempted: {results['total_swaps_attempted']}")
        print(f"Successful swaps: {results['successful_swaps']}")
        print(f"Failed swaps: {results['failed_swaps']}")
        print(f"Initial MON: {results['initial_mon']:.6f}")
        print(f"Final MON: {results['final_mon']:.6f}")
        
        net_change = results['final_mon'] - results['initial_mon']
        if net_change >= 0:
            print(f"Net change: +{net_change:.6f} MON")
        else:
            print(f"Net change: {net_change:.6f} MON")
        
        if results['tokens_swapped']:
            print("\nTokens swapped:")
            for token in results['tokens_swapped']:
                print(f"- {token}")
        
        print(f"\nDuration: {results['duration_minutes']:.2f} minutes")
    
    def update_terminal_title(self):
        """Update terminal title with current wallet and DEX"""
        if not self.current_wallet or not self.current_dex:
            return
            
        wallet_short = utils.format_wallet_address(self.current_wallet.address)
        dex_name = config.DEX_CONFIGS[self.current_dex_key].name
        
        # Set terminal title
        if os.name == 'nt':  # Windows
            os.system(f"title Monad Swapper - {wallet_short} - {dex_name}")
        else:  # Unix/Linux/MacOS
            print(f"\033]0;Monad Swapper - {wallet_short} - {dex_name}\007", end="")
    
    def single_swap_menu(self):
        """Handle single swap (MON -> token -> MON) flow"""
        self.display_banner()
        self.display_wallet_info()
        self.display_dex_info()
        print("\nSingle Swap (MON → Token → MON)\n")
        
        # Select token
        token_symbol = self.select_token_menu()
        if not token_symbol:
            return
        
        # Get token details
        token = self.token_manager.get_token_by_symbol(token_symbol)
        if not token:
            print(f"Token not found: {token_symbol}")
            input("\nPress Enter to continue...")
            return
        
        # Get current MON balance
        current_mon = self.current_dex.get_mon_balance()
        
        # Get MON amount
        amount = self.get_amount_input(
            max_amount=current_mon * 0.95,  # Leave some for gas
            prompt=f"MON amount to swap (max {current_mon * 0.95:.6f}, or 'back' to cancel): "
        )
        
        if amount is None:
            return
        
        # Confirm the swap
        if not self.confirm_operation(
            f"Ready to swap {amount:.6f} MON → {token_symbol} → MON using {config.DEX_CONFIGS[self.current_dex_key].name}. Proceed?"
        ):
            print("Swap cancelled.")
            input("\nPress Enter to continue...")
            return
        
        print(f"\nPerforming swap: {amount:.6f} MON → {token_symbol} → MON")
        
        try:
            # Perform round-trip swap
            result = self.current_dex.perform_round_trip(token_symbol, amount)
            
            # Show result
            self.show_swap_result(result)
            
            # Update DEX success rate
            self.dex_factory.update_dex_success_rate(
                self.current_dex_key, 
                result['success']
            )
            
        except Exception as e:
            print(f"\n❌ An error occurred: {e}")
            logger.error(f"Error in single swap: {e}")
            logger.debug(traceback.format_exc())
        
        input("\nPress Enter to continue...")
    
    def multiple_swaps_menu(self):
        """Handle multiple random swaps flow"""
        self.display_banner()
        self.display_wallet_info()
        self.display_dex_info()
        print("\nMultiple Random Swaps\n")
        
        # Get swap parameters
        try:
            num_swaps = int(input("Number of swaps to perform (1-10): "))
            if num_swaps < 1 or num_swaps > 10:
                print("Number of swaps must be between 1 and 10.")
                input("\nPress Enter to continue...")
                return
        except ValueError:
            print("Please enter a valid number.")
            input("\nPress Enter to continue...")
            return
        
        # Get current MON balance
        current_mon = self.current_dex.get_mon_balance()
        max_per_swap = current_mon / (num_swaps * 2)  # Leave room for gas and failed swaps
        
        # Get MON amount per swap
        amount = self.get_amount_input(
            max_amount=max_per_swap,
            prompt=f"MON amount per swap (max {max_per_swap:.6f}, or 'back' to cancel): "
        )
        
        if amount is None:
            return
        
        # Confirm the operation
        if not self.confirm_operation(
            f"Ready to perform {num_swaps} random swaps with {amount:.6f} MON each using {config.DEX_CONFIGS[self.current_dex_key].name}. Proceed?"
        ):
            print("Operation cancelled.")
            input("\nPress Enter to continue...")
            return
        
        print(f"\nStarting {num_swaps} random swaps...")
        
        try:
            # Perform random swaps
            results = self.current_dex.perform_random_swaps(
                num_swaps=num_swaps,
                mon_per_swap=amount
            )
            
            # Show results
            self.show_random_swaps_results(results)
            
        except Exception as e:
            print(f"\n❌ An error occurred: {e}")
            logger.error(f"Error in multiple swaps: {e}")
            logger.debug(traceback.format_exc())
        
        input("\nPress Enter to continue...")
    
    def automated_session_menu(self):
        """Handle automated session flow"""
        self.display_banner()
        self.display_wallet_info()
        self.display_dex_info()
        print("\nAutomated Swap Session\n")
        
        # Get session parameters
        try:
            cycles = int(input("Number of cycles (1-10): "))
            if cycles < 1 or cycles > 10:
                print("Number of cycles must be between 1 and 10.")
                input("\nPress Enter to continue...")
                return
                
            swaps = int(input("Swaps per cycle (1-5): "))
            if swaps < 1 or swaps > 5:
                print("Swaps per cycle must be between 1 and 5.")
                input("\nPress Enter to continue...")
                return
                
            delay = int(input("Minutes between cycles (1-60): "))
            if delay < 1 or delay > 60:
                print("Delay must be between 1 and 60 minutes.")
                input("\nPress Enter to continue...")
                return
        except ValueError:
            print("Please enter a valid number.")
            input("\nPress Enter to continue...")
            return
        
        # Get current MON balance
        current_mon = self.current_dex.get_mon_balance()
        total_swaps = cycles * swaps
        max_per_swap = current_mon / (total_swaps * 2)  # Leave room for gas and failed swaps
        
        # Get MON amount per swap
        amount = self.get_amount_input(
            max_amount=max_per_swap,
            prompt=f"MON amount per swap (max {max_per_swap:.6f}, or 'back' to cancel): "
        )
        
        if amount is None:
            return
        
        # Calculate and show session details
        min_duration = (cycles - 1) * delay
        max_duration = (cycles - 1) * delay * 1.2  # Account for random variation
        
        print("\nAutomated Session Details:")
        print(f"DEX: {config.DEX_CONFIGS[self.current_dex_key].name}")
        print(f"Total cycles: {cycles}")
        print(f"Swaps per cycle: {swaps}")
        print(f"Total swaps: {total_swaps}")
        print(f"MON per swap: {amount:.6f}")
        print(f"Estimated duration: {min_duration}-{max_duration:.1f} minutes")
        print(f"Maximum MON that could be used: {amount * total_swaps * 1.5:.6f}")
        
        # Confirm the operation
        if not self.confirm_operation("Ready to start automated session. Proceed?"):
            print("Operation cancelled.")
            input("\nPress Enter to continue...")
            return
        
        print(f"\nStarting automated swap session...")
        print("You can press Ctrl+C at any time to interrupt the session.")
        
        try:
            # Create a results structure
            results = {
                "dex": config.DEX_CONFIGS[self.current_dex_key].name,
                "cycles_completed": 0,
                "total_swaps_attempted": 0,
                "successful_swaps": 0,
                "failed_swaps": 0,
                "tokens_swapped": [],
                "initial_mon": self.current_dex.get_mon_balance(),
                "final_mon": 0,
                "start_time": time.time(),
                "end_time": None,
                "swap_results": []
            }
            
            # Store initial balance
            initial_mon = results["initial_mon"]
            
            # Run cycles
            for cycle in range(cycles):
                try:
                    print(f"\nStarting cycle {cycle + 1}/{cycles}")
                    print("-" * 50)
                    
                    # Perform random swaps for this cycle
                    cycle_results = self.current_dex.perform_random_swaps(
                        num_swaps=swaps,
                        mon_per_swap=amount
                    )
                    
                    # Update results
                    results["cycles_completed"] += 1
                    results["total_swaps_attempted"] += cycle_results.get("total_swaps_attempted", 0)
                    results["successful_swaps"] += cycle_results.get("successful_swaps", 0)
                    results["failed_swaps"] += cycle_results.get("failed_swaps", 0)
                    results["swap_results"].append(cycle_results)
                    
                    # Add tokens swapped
                    for token in cycle_results.get("tokens_swapped", []):
                        if token not in results["tokens_swapped"]:
                            results["tokens_swapped"].append(token)
                    
                    # Wait between cycles if not the last one
                    if cycle < cycles - 1:
                        wait_time = delay * 60  # Convert to seconds
                        print(f"\nCycle {cycle + 1} completed. Waiting {delay} minutes before next cycle...")
                        
                        # Show countdown
                        for remaining in range(wait_time, 0, -10):
                            mins, secs = divmod(remaining, 60)
                            print(f"Time remaining: {mins:02d}:{secs:02d}", end="\r")
                            time.sleep(10)
                        
                        print("\nStarting next cycle...")
                    
                except KeyboardInterrupt:
                    print("\nSession interrupted by user!")
                    break
                    
                except Exception as e:
                    print(f"\n❌ An error occurred in cycle {cycle + 1}: {e}")
                    logger.error(f"Error in cycle {cycle + 1}: {e}")
                    logger.debug(traceback.format_exc())
                    
                    # Ask if user wants to continue
                    if not self.confirm_operation("Continue with next cycle?"):
                        print("Session terminated by user.")
                        break
            
            # Calculate final stats
            results["end_time"] = time.time()
            results["duration_minutes"] = (results["end_time"] - results["start_time"]) / 60
            results["final_mon"] = self.current_dex.get_mon_balance()
            results["mon_spent"] = initial_mon - results["final_mon"]
            
            # Save results to JSON file
            try:
                timestamp = time.strftime("%Y%m%d-%H%M%S")
                filename = f"automated_session_{self.current_dex_key}_{timestamp}.json"
                utils.save_json(results, filename)
                print(f"\nResults saved to {filename}")
            except Exception as e:
                logger.error(f"Error saving results: {e}")
            
            # Show summary
            print("\nAutomated Session Results:")
            print("-" * 70)
            print(f"DEX used: {results['dex']}")
            print(f"Cycles completed: {results['cycles_completed']}/{cycles}")
            print(f"Successful swaps: {results['successful_swaps']}/{results['total_swaps_attempted']}")
            
            if results['tokens_swapped']:
                print("\nTokens swapped:")
                for token in results['tokens_swapped']:
                    print(f"- {token}")
            
            print(f"\nInitial MON balance: {results['initial_mon']:.6f} MON")
            print(f"Final MON balance: {results['final_mon']:.6f} MON")
            print(f"Net change: {results['final_mon'] - results['initial_mon']:.6f} MON")
            print(f"Session duration: {results['duration_minutes']:.1f} minutes")
            
        except Exception as e:
            print(f"\n❌ An error occurred: {e}")
            logger.error(f"Error in automated session: {e}")
            logger.debug(traceback.format_exc())
        
        input("\nPress Enter to continue...")
    
    def main_menu(self):
        """Display and handle main menu"""
        while True:
            self.display_banner()
            self.display_wallet_info()
            self.display_dex_info()
            
            print("\nMAIN MENU\n")
            print("1. Single swap (MON → Token → MON)")
            print("2. Multiple random swaps")
            print("3. Automated swap session")
            print("4. Change DEX")
            print("5. Rotate wallet")
            print("6. View token balances")
            print("7. View wallet status")
            print("8. Re-scan tokens")
            print("9. Exit")
            
            try:
                choice = input("\nSelect option (1-9): ")
                
                if choice == "1":
                    self.single_swap_menu()
                elif choice == "2":
                    self.multiple_swaps_menu()
                elif choice == "3":
                    self.automated_session_menu()
                elif choice == "4":
                    dex_key = self.select_dex_menu()
                    if dex_key:
                        if self._set_dex(dex_key):
                            print(f"Switched to {config.DEX_CONFIGS[dex_key].name} DEX")
                        else:
                            print(f"Failed to switch to {dex_key} DEX")
                        self.update_terminal_title()
                    input("\nPress Enter to continue...")
                elif choice == "5":
                    if self._rotate_wallet():
                        print(f"Rotated to wallet: {self.current_wallet.address}")
                        self.update_terminal_title()
                    else:
                        print("No other active wallets available")
                    input("\nPress Enter to continue...")
                elif choice == "6":
                    self.display_banner()
                    self.list_available_tokens(show_balances=True)
                    input("\nPress Enter to continue...")
                elif choice == "7":
                    self.display_banner()
                    self.list_all_wallets()
                    input("\nPress Enter to continue...")
                elif choice == "8":
                    print("\nRe-scanning tokens...")
                    self.token_manager.discover_tokens()
                    print(f"Found {len(self.token_manager.tokens)} tokens")
                    input("\nPress Enter to continue...")
                elif choice == "9":
                    if self.confirm_operation("Are you sure you want to exit?"):
                        print("Goodbye!")
                        break
                else:
                    print("Invalid choice. Please enter a number between 1 and 9.")
                    input("\nPress Enter to continue...")
                    
            except KeyboardInterrupt:
                if self.confirm_operation("\nAre you sure you want to exit?"):
                    print("Goodbye!")
                    break
                    
            except Exception as e:
                print(f"\n❌ An error occurred: {e}")
                logger.error(f"Error in main menu: {e}")
                logger.debug(traceback.format_exc())
                input("\nPress Enter to continue...")
                