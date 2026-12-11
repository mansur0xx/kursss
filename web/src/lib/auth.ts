import Keycloak from "keycloak-js";

interface AuthConfig {
  url: string;
  realm: string;
  clientId: string;
}

// Токен ТЕК жадта (Keycloak instance ішінде) сақталады — localStorage/sessionStorage қолданылмайды.
let keycloakInstance: Keycloak | null = null;
let initPromise: Promise<boolean> | null = null;

async function fetchAuthConfig(): Promise<AuthConfig> {
  const res = await fetch("/api/auth/config", { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: Auth конфигурациясын жүктеу сәтсіз аяқталды`);
  }
  return (await res.json()) as AuthConfig;
}

export async function initAuth(): Promise<boolean> {
  if (typeof window === "undefined") return false;
  if (initPromise) return initPromise;

  initPromise = (async () => {
    const config = await fetchAuthConfig();
    const kc = new Keycloak({
      url: config.url,
      realm: config.realm,
      clientId: config.clientId,
    });
    keycloakInstance = kc;

    return kc.init({
      onLoad: "check-sso",
      pkceMethod: "S256",
      checkLoginIframe: false,
    });
  })();

  try {
    return await initPromise;
  } catch (err) {
    initPromise = null;
    keycloakInstance = null;
    throw err;
  }
}

export async function login(): Promise<void> {
  if (!keycloakInstance) {
    await initAuth();
  }
  if (!keycloakInstance) {
    throw new Error("Keycloak клиенті іске қосылмады");
  }
  await keycloakInstance.login({
    redirectUri: window.location.origin,
  });
}

export async function logout(): Promise<void> {
  if (!keycloakInstance) return;
  await keycloakInstance.logout({
    redirectUri: window.location.origin,
  });
}

export function isAuthenticated(): boolean {
  return Boolean(keycloakInstance?.authenticated);
}

export async function getToken(): Promise<string | null> {
  if (!keycloakInstance || !keycloakInstance.authenticated) {
    return null;
  }
  try {
    await keycloakInstance.updateToken(30);
  } catch {
    await keycloakInstance.login({
      redirectUri: window.location.origin,
    });
    return null;
  }
  return keycloakInstance.token ?? null;
}
