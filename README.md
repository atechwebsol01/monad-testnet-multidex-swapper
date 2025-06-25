# Monad Testnet Multi-DEX Swapper

A cross-DEX, interactive token swapper for the Monad Testnet. Supports multiple DEXes (Uniswap, Kuru, Nadfun) and multiple wallets, with a user-friendly command-line interface.

## Features

- Swap tokens across multiple Monad testnet DEXes
- Manage multiple wallets
- Token discovery and management
- Interactive CLI menu
- Logging and error handling

## Setup

1. **Clone the repo:**
   ```powershell
   git clone https://github.com/atechwebsol01/monad-testnet-multidex-swapper.git
   cd monad-testnet-multidex-swapper
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv monad-env
   .\monad-env\Scripts\Activate.ps1
   ```
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Configure your wallets:**
   - Use a `.env` file with `PRIVATE_KEY` and `MONAD_WALLET_ADDRESS`, or
   - Create a `wallets.json` or `wallets.csv` file with your wallet info.

## Usage

Run the main script:
```powershell
python monad_swapper.py
```

Follow the interactive menu to select wallets, DEXes, and perform swaps.

## Security

- **Never commit your private keys or sensitive wallet files.**
- All sensitive files are excluded via `.gitignore`.

## License

MIT