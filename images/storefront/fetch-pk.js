/**
 * Fetches the publishable API key from the Medusa backend.
 * Waits for backend to be healthy, authenticates as admin,
 * and prints the publishable key token to stdout.
 */
const backendUrl = process.env.MEDUSA_BACKEND_URL || "http://localhost:9000"

async function main() {
  // Wait for backend to be healthy (up to 10 minutes)
  let retries = 120
  process.stderr.write(`Waiting for backend at ${backendUrl}...\n`)

  while (retries > 0) {
    try {
      const res = await fetch(`${backendUrl}/health`)
      if (res.ok) {
        process.stderr.write("Backend is healthy!\n")
        break
      }
    } catch {
      // Backend not ready yet
    }
    retries--
    await new Promise((r) => setTimeout(r, 5000))
  }

  if (retries === 0) {
    process.stderr.write("Backend not ready after 10 minutes\n")
    process.exit(1)
  }

  // Authenticate as admin
  const authRes = await fetch(`${backendUrl}/auth/user/emailpass`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: "admin@medusa-test.com",
      password: "supersecret123",
    }),
  })

  const authData = await authRes.json()
  const token = authData.token

  if (!token) {
    process.stderr.write(
      `Failed to authenticate: ${JSON.stringify(authData)}\n`
    )
    process.exit(1)
  }

  // Get publishable API keys
  const keysRes = await fetch(`${backendUrl}/admin/api-keys?type=publishable`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  const keysData = await keysRes.json()

  if (keysData.api_keys && keysData.api_keys.length > 0) {
    // Print only the token to stdout (stderr used for logging)
    process.stdout.write(keysData.api_keys[0].token)
  } else {
    process.stderr.write("No publishable API key found\n")
    process.exit(1)
  }
}

main().catch((err) => {
  process.stderr.write(`Error: ${err.message}\n`)
  process.exit(1)
})
