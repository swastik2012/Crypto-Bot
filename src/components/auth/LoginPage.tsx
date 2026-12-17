import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  ShieldCheck,
  Eye,
  Lock,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  Bot,
  Activity,
} from 'lucide-react';
import { LiquidBackground } from '../common/LiquidBackground';
import {
  signInWithFirebaseGooglePopup,
  type FirebaseClientConfig,
} from '../../lib/firebase';
import { api, type AuthUserProfile } from '../../services/api';

interface LoginPageProps {
  firebaseConfigured: boolean;
  firebaseConfig?: Partial<FirebaseClientConfig>;
  onLoginSuccess: (user: AuthUserProfile, accessToken: string) => void;
}

const GoogleLogoIcon: React.FC = () => (
  <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
    <path
      fill="#4285F4"
      d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3.01h3.87c2.26-2.08 3.56-5.15 3.56-8.66z"
    />
    <path
      fill="#34A853"
      d="M12 24c3.24 0 5.95-1.07 7.93-2.9l-3.87-3.01c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.1A12 12 0 0 0 12 24z"
    />
    <path
      fill="#FBBC05"
      d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.8.14-1.57.38-2.29V6.61H1.28A12 12 0 0 0 0 12c0 1.93.46 3.76 1.28 5.39l4-3.1z"
    />
    <path
      fill="#EA4335"
      d="M12 4.76c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61l4 3.1C6.23 6.87 8.88 4.76 12 4.76z"
    />
  </svg>
);

export const LoginPage: React.FC<LoginPageProps> = ({
  firebaseConfigured,
  firebaseConfig,
  onLoginSuccess,
}) => {
  const [loadingRole, setLoadingRole] = useState<'admin' | 'viewer' | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleGoogleSignIn = async (loginType: 'admin' | 'viewer') => {
    setErrorMsg(null);
    setLoadingRole(loginType);
    try {
      const fbResult = await signInWithFirebaseGooglePopup(firebaseConfig);
      const authResp = await api.firebaseLogin(fbResult.idToken, loginType);
      onLoginSuccess(authResp.user, authResp.access_token);
    } catch (err: any) {
      const code = err?.code || '';
      const rawMsg = err?.message || 'Google authentication failed.';
      if (code === 'auth/unauthorized-domain') {
        setErrorMsg(
          'This domain is not authorized in Firebase Console (Authentication → Settings → Authorized domains). Add this hostname without protocol/port.'
        );
      } else if (code === 'auth/popup-closed-by-user') {
        setErrorMsg('Google sign-in popup was closed before completing authentication.');
      } else {
        setErrorMsg(rawMsg);
      }
    } finally {
      setLoadingRole(null);
    }
  };

  return (
    <div className="relative min-h-screen w-full flex flex-col items-center justify-center px-4 py-8 bg-slate-100 dark:bg-[#070A11] text-slate-900 dark:text-slate-100 font-sans overflow-hidden">
      <LiquidBackground />

      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="relative z-10 w-full max-w-4xl space-y-6"
      >
        {/* Brand Header */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/15 border border-cyan-500/30 text-cyan-400 font-mono text-xs font-bold">
            <Bot className="w-3.5 h-3.5" />
            <span>AetherTrade AI v2.7 · Firebase Google Access Gate</span>
          </div>
          <h1 className="text-2xl sm:text-4xl font-black tracking-tight text-slate-900 dark:text-white">
            Sign in to AetherTrade Terminal
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 max-w-xl mx-auto font-mono">
            Choose your access portal below. Both portals authenticate via Google Sign-In with strict server-enforced Admin vs. Read-Only Visitor permissions.
          </p>
        </div>

        {/* Configuration Notice Banner if Firebase Config Missing */}
        {!firebaseConfigured && (
          <div className="p-4 rounded-2xl bg-amber-500/15 border border-amber-500/40 text-amber-200 font-mono text-xs flex items-start gap-3">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-amber-300">Firebase Project Configuration Pending</p>
              <p className="mt-1 text-amber-200/90">
                Set <code className="px-1 py-0.5 rounded bg-black/30">FIREBASE_API_KEY</code>,{' '}
                <code className="px-1 py-0.5 rounded bg-black/30">FIREBASE_PROJECT_ID</code>, and{' '}
                <code className="px-1 py-0.5 rounded bg-black/30">FIREBASE_APP_ID</code> in{' '}
                <code className="px-1 py-0.5 rounded bg-black/30">backend/.env</code> (with Google provider enabled in Firebase Auth) to activate popup sign-in.
              </p>
            </div>
          </div>
        )}

        {/* Error Alert */}
        {errorMsg && (
          <motion.div
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            className="p-3.5 rounded-2xl bg-rose-500/15 border border-rose-500/40 text-rose-300 font-mono text-xs flex items-start gap-2.5"
          >
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </motion.div>
        )}

        {/* Dual Separate Login Cards: Admin vs Visitor */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {/* Card 1: Admin Login */}
          <div className="p-6 rounded-3xl bg-white/90 dark:bg-dark-900/85 backdrop-blur-xl border border-cyan-500/40 shadow-xl flex flex-col justify-between space-y-5">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="p-2.5 rounded-2xl bg-gradient-to-tr from-cyan-500 to-blue-600 text-white shadow-glow-cyan">
                  <ShieldCheck className="w-5 h-5" />
                </div>
                <span className="px-2.5 py-1 rounded-full bg-cyan-500/15 border border-cyan-500/30 text-cyan-400 font-mono text-[10px] font-bold uppercase tracking-wider">
                  Full Control
                </span>
              </div>
              <div>
                <h2 className="text-lg font-black text-slate-900 dark:text-white">
                  Admin Login
                </h2>
                <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-1">
                  Restricted to allowlisted admin Google accounts. Rejects unauthorized emails at the API layer.
                </p>
              </div>
              <ul className="space-y-1.5 text-xs font-mono text-slate-600 dark:text-slate-300 pt-1">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  <span>Execute manual trades &amp; close open positions</span>
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  <span>Reset virtual paper DB &amp; toggle 30m Auto-Trader</span>
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  <span>Run live 6-Stage AI debates, audits &amp; config updates</span>
                </li>
              </ul>
            </div>

            <button
              type="button"
              disabled={!firebaseConfigured || loadingRole !== null}
              onClick={() => handleGoogleSignIn('admin')}
              className="w-full py-3 px-4 rounded-2xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-mono text-xs sm:text-sm font-black flex items-center justify-center gap-2.5 shadow-lg transition-all cursor-pointer"
            >
              <span className="p-1 rounded-full bg-white">
                <GoogleLogoIcon />
              </span>
              <span>
                {loadingRole === 'admin'
                  ? 'Verifying Admin Google Account...'
                  : 'Admin Sign In with Google'}
              </span>
            </button>
          </div>

          {/* Card 2: Visitor / Viewer Login */}
          <div className="p-6 rounded-3xl bg-white/90 dark:bg-dark-900/85 backdrop-blur-xl border border-slate-300/60 dark:border-white/15 shadow-xl flex flex-col justify-between space-y-5">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="p-2.5 rounded-2xl bg-gradient-to-tr from-emerald-500 to-teal-600 text-white shadow-lg">
                  <Eye className="w-5 h-5" />
                </div>
                <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 font-mono text-[10px] font-bold uppercase tracking-wider flex items-center gap-1">
                  <Lock className="w-3 h-3" /> Read-Only
                </span>
              </div>
              <div>
                <h2 className="text-lg font-black text-slate-900 dark:text-white">
                  Visitor Login
                </h2>
                <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-1">
                  Open to any verified Google user in strict view-only mode. Mutations return HTTP 403.
                </p>
              </div>
              <ul className="space-y-1.5 text-xs font-mono text-slate-600 dark:text-slate-300 pt-1">
                <li className="flex items-center gap-2">
                  <Activity className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                  <span>Watch live charts, signals, PnL &amp; AI debate logs</span>
                </li>
                <li className="flex items-center gap-2">
                  <Lock className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                  <span>Cannot enter trades, stop/close positions, or reset DB</span>
                </li>
                <li className="flex items-center gap-2">
                  <Sparkles className="w-3.5 h-3.5 text-purple-400 shrink-0" />
                  <span>View AI Playbook learnings &amp; Offline ML metrics</span>
                </li>
              </ul>
            </div>

            <button
              type="button"
              disabled={!firebaseConfigured || loadingRole !== null}
              onClick={() => handleGoogleSignIn('viewer')}
              className="w-full py-3 px-4 rounded-2xl bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs sm:text-sm font-black flex items-center justify-center gap-2.5 border border-slate-300/30 shadow-md transition-all cursor-pointer"
            >
              <GoogleLogoIcon />
              <span>
                {loadingRole === 'viewer'
                  ? 'Signing In as Visitor...'
                  : 'Visitor Sign In with Google (Read-Only)'}
              </span>
            </button>
          </div>
        </div>
      </motion.div>
    </div>
  );
};
