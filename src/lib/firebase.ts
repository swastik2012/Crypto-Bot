import { initializeApp, getApps, type FirebaseApp } from 'firebase/app';
import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  signOut,
  type Auth,
} from 'firebase/auth';

export interface FirebaseClientConfig {
  apiKey: string;
  authDomain: string;
  projectId: string;
  storageBucket?: string;
  messagingSenderId?: string;
  appId: string;
  measurementId?: string;
}

let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;

export function getEnvFirebaseConfig(): Partial<FirebaseClientConfig> {
  return {
    apiKey: import.meta.env.VITE_FIREBASE_API_KEY || undefined,
    authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || undefined,
    projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || undefined,
    storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || undefined,
    messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || undefined,
    appId: import.meta.env.VITE_FIREBASE_APP_ID || undefined,
  };
}

export function initFirebaseAuthClient(serverConfig?: Partial<FirebaseClientConfig>): Auth {
  if (cachedAuth) return cachedAuth;

  const envCfg = getEnvFirebaseConfig();
  const merged: Partial<FirebaseClientConfig> = {
    apiKey: envCfg.apiKey || serverConfig?.apiKey,
    authDomain: envCfg.authDomain || serverConfig?.authDomain,
    projectId: envCfg.projectId || serverConfig?.projectId,
    storageBucket: envCfg.storageBucket || serverConfig?.storageBucket,
    messagingSenderId: envCfg.messagingSenderId || serverConfig?.messagingSenderId,
    appId: envCfg.appId || serverConfig?.appId,
  };

  if (!merged.authDomain && merged.projectId) {
    merged.authDomain = `${merged.projectId}.firebaseapp.com`;
  }

  if (!merged.apiKey || !merged.projectId || !merged.appId) {
    throw new Error('Firebase Web SDK configuration is incomplete.');
  }

  cachedApp = getApps().length > 0 ? getApps()[0] : initializeApp(merged as FirebaseClientConfig);
  cachedAuth = getAuth(cachedApp);
  return cachedAuth;
}

export async function signInWithFirebaseGooglePopup(
  serverConfig?: Partial<FirebaseClientConfig>
): Promise<{ idToken: string; email: string; displayName: string; photoURL: string }> {
  const auth = initFirebaseAuthClient(serverConfig);
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: 'select_account' });

  const result = await signInWithPopup(auth, provider);
  const idToken = await result.user.getIdToken(true);
  return {
    idToken,
    email: result.user.email || '',
    displayName: result.user.displayName || '',
    photoURL: result.user.photoURL || '',
  };
}

export async function signOutFirebaseClient(): Promise<void> {
  if (!cachedAuth) return;
  try {
    await signOut(cachedAuth);
  } catch (err) {
    console.warn('[Firebase SignOut Notice]', err);
  }
}
