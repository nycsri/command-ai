import { GoogleLogin, GoogleLoginProps } from '@react-oauth/google'
import axios from 'axios'
import './LoginPage.css'

interface LoginPageProps {
  apiUrl: string
  onLogin: (token: string, user: { email: string; name: string; picture: string }) => void
}

export default function LoginPage({ apiUrl, onLogin }: LoginPageProps) {
  const handleSuccess: GoogleLoginProps['onSuccess'] = async (credentialResponse) => {
    const credential = credentialResponse.credential
    if (!credential) return

    try {
      const { data } = await axios.post(`${apiUrl}/auth/google`, { credential })
      onLogin(data.token, data.user)
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Authentication failed'
      alert(`Sign-in failed: ${msg}`)
    }
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-logo">🤖</div>
        <h1 className="login-title">Command-AI</h1>
        <p className="login-subtitle">AI-powered content generation</p>

        <div className="login-divider" />

        <p className="login-prompt">Sign in to continue</p>

        <div className="login-google-btn">
          <GoogleLogin
            onSuccess={handleSuccess}
            onError={() => alert('Google Sign-In failed. Please try again.')}
            useOneTap
            theme="filled_blue"
            shape="pill"
            size="large"
            text="signin_with"
          />
        </div>

        <p className="login-footer">
          Access is restricted to authorised accounts.
        </p>
      </div>
    </div>
  )
}
