#!/usr/bin/env python3
"""
Example: Using the Sandbox SDK

This example demonstrates how to use the Sandbox SDK to:
1. Create a sandbox
2. Write files
3. Install dependencies
4. Run a development server
5. Get the preview URL

Run this after starting the sandbox service:
    docker-compose -f docker-compose.dev.yml up -d sandbox-service
    python examples/basic_usage.py
"""

import asyncio
import os
import sys

# Add SDK to path for development
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk", "python"))

from sandbox_sdk import SandboxClient


async def main():
    print("=" * 60)
    print("Sandbox SDK Example")
    print("=" * 60)
    
    # Create client (uses Docker backend by default)
    async with SandboxClient() as client:
        print(f"\n✓ Connected to {client.backend_name} backend")
        
        # Check health
        health = await client.health_check()
        print(f"✓ Health check: {health['status']}")
        
        # Create a sandbox
        print("\n→ Creating sandbox with Node.js 20...")
        sandbox = await client.create_sandbox(
            template="nodejs-20",
            memory_mb=512,
            exposed_ports=[5173],
        )
        print(f"✓ Sandbox created: {sandbox.id}")
        
        try:
            # Write package.json
            print("\n→ Writing package.json...")
            package_json = """{
  "name": "sandbox-test",
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite"
  },
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.2.0",
    "vite": "^5.0.0"
  }
}"""
            await sandbox.write_file("package.json", package_json)
            print("✓ package.json written")
            
            # Write vite.config.js
            print("\n→ Writing vite.config.js...")
            vite_config = """import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
  }
})"""
            await sandbox.write_file("vite.config.js", vite_config)
            print("✓ vite.config.js written")
            
            # Write index.html
            print("\n→ Writing index.html...")
            index_html = """<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Sandbox Test App</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>"""
            await sandbox.write_file("index.html", index_html)
            print("✓ index.html written")
            
            # Write React component
            print("\n→ Writing React app...")
            await sandbox.mkdir("src")
            
            main_jsx = """import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)"""
            await sandbox.write_file("src/main.jsx", main_jsx)
            
            app_jsx = """import React, { useState } from 'react'

function App() {
  const [count, setCount] = useState(0)

  return (
    <div style={{ 
      fontFamily: 'system-ui', 
      maxWidth: '800px', 
      margin: '0 auto', 
      padding: '2rem',
      textAlign: 'center'
    }}>
      <h1 style={{ color: '#646cff' }}>🚀 Sandbox Test App</h1>
      <p>This React app is running inside a sandboxed environment!</p>
      
      <div style={{ marginTop: '2rem' }}>
        <button 
          onClick={() => setCount(c => c + 1)}
          style={{
            padding: '0.6em 1.2em',
            fontSize: '1em',
            fontWeight: '500',
            backgroundColor: '#1a1a1a',
            color: 'white',
            border: '1px solid transparent',
            borderRadius: '8px',
            cursor: 'pointer',
          }}
        >
          Count is {count}
        </button>
      </div>
      
      <p style={{ marginTop: '2rem', color: '#888' }}>
        Edit <code>src/App.jsx</code> and save to test HMR
      </p>
    </div>
  )
}

export default App"""
            await sandbox.write_file("src/App.jsx", app_jsx)
            print("✓ React app written")
            
            # List files
            print("\n→ Listing files...")
            files = await sandbox.list_files("/app")
            for f in files:
                icon = "📁" if f.is_directory else "📄"
                print(f"   {icon} {f.path}")
            
            # Install dependencies
            print("\n→ Installing dependencies (this may take a minute)...")
            result = await sandbox.exec("npm install", timeout=120)
            if result.exit_code == 0:
                print("✓ Dependencies installed")
            else:
                print(f"✗ npm install failed: {result.stderr}")
                return
            
            # Start dev server
            print("\n→ Starting development server...")
            process = await sandbox.spawn("npm run dev", ports=[5173])
            print(f"✓ Dev server started (process: {process.id})")
            
            # Wait a bit for server to start
            await asyncio.sleep(3)
            
            # Get preview URL
            preview_url = sandbox.get_preview_url(5173)
            print(f"\n" + "=" * 60)
            print(f"🌐 Preview URL: {preview_url}")
            print("=" * 60)
            
            # Show process logs
            print("\n→ Recent server logs:")
            async for log in sandbox.process_logs(process.id, follow=False):
                for line in log.split("\n")[:10]:
                    if line.strip():
                        print(f"   {line}")
                break
            
            # Keep running until user interrupts
            print("\n✓ Sandbox is running! Press Ctrl+C to stop...")
            try:
                while True:
                    await asyncio.sleep(1)
            except KeyboardInterrupt:
                print("\n\n→ Shutting down...")
        
        finally:
            # Cleanup
            print("→ Terminating sandbox...")
            await sandbox.terminate()
            print("✓ Sandbox terminated")
    
    print("\n✓ Done!")


if __name__ == "__main__":
    asyncio.run(main())
