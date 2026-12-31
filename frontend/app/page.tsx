"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

type User = {
  id: string;
  tenant_id: string;
  business_id: string | null;
  business_name: string;
  email: string;
  role: string;
};
type Workspace = { tenant_id: string; business_id: string | null; business_name: string; status: string; role: string };
type Service = {
  id: string;
  name: string;
  description: string | null;
  duration_minutes: number;
  price_minor: number;
  currency: string;
  is_active: boolean;
};
type Appointment = {
  id: string;
  service_id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string;
  starts_at: string;
  ends_at: string;
  status: string;
};
type BusinessHour = {
  weekday: number;
  is_closed: boolean;
  opens_at: string | null;
  closes_at: string | null;
};
type Conversation = {
  id: string;
  customer_phone: string;
  status: "active" | "human_required" | "closed";
  last_inbound_at: string;
  is_opted_out: boolean;
  opted_out_at: string | null;
};
type ConversationMessage = {
  id: string;
  direction: "inbound" | "outbound";
  message_type: string;
  body: string | null;
  delivery_status: string;
  occurred_at: string;
};
type Connection = {
  tenant_id: string;
  phone_number_id: string;
  business_account_id: string;
  status: "pending" | "active" | "disabled";
  display_phone_number?: string | null;
  verified_name?: string | null;
  token_expires_at?: string | null;
  onboarding_error_code?: string | null;
} | null;

type TelegramOwnerStatus = { linked: boolean; status: string; linked_at?: string | null };
type TelegramBookingStatus = { connected: boolean; booking_link: string | null; status?: string };
type LifecycleStatus = { status: "active" | "deactivated"; tenant_id: string };
type LifecycleTransitionResponse = LifecycleStatus & { changed: boolean };
type Tab = "overview" | "appointments" | "inbox" | "services" | "hours" | "whatsapp" | "telegram" | "account";

type FacebookLoginResponse = {
  authResponse?: { code?: string };
  status?: string;
};
type EmbeddedSignupMessage = {
  type?: string;
  event?: string;
  data?: { waba_id?: string; phone_number_id?: string; error_message?: string };
};
declare global {
  interface Window {
    FB?: {
      init: (options: { appId: string; cookie: boolean; xfbml: boolean; version: string }) => void;
      login: (
        callback: (response: FacebookLoginResponse) => void,
        options: Record<string, unknown>,
      ) => void;
    };
  }
}

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof payload.detail === "string" ? payload.detail : `Request failed (${response.status})`,
    );
  }
  return payload as T;
}

function money(minor: number): string {
  return new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency: "NGN",
    maximumFractionDigits: 2,
  }).format(minor / 100);
}

function dateTime(value: string): string {
  return new Intl.DateTimeFormat("en-NG", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Africa/Lagos",
  }).format(new Date(value));
}

function shortDate(value: string): string {
  return new Intl.DateTimeFormat("en-NG", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "Africa/Lagos",
  }).format(new Date(value));
}

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceSelectionOpen, setWorkspaceSelectionOpen] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authForm, setAuthForm] = useState({
    business_name: "",
    email: "",
    password: "",
    business_timezone: "Africa/Lagos",
  });
  const [services, setServices] = useState<Service[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [hoursConfigured, setHoursConfigured] = useState(false);
  const [hours, setHours] = useState<BusinessHour[]>(
    weekdays.map((_, weekday) => ({
      weekday,
      is_closed: weekday >= 5,
      opens_at: weekday >= 5 ? null : "09:00:00",
      closes_at: weekday >= 5 ? null : "17:00:00",
    })),
  );
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [connection, setConnection] = useState<Connection>(null);
  const [telegramOwner, setTelegramOwner] = useState<TelegramOwnerStatus>({ linked: false, status: "disconnected" });
  const [telegramBooking, setTelegramBooking] = useState<TelegramBookingStatus>({ connected: false, booking_link: null });
  const [telegramOwnerDeepLink, setTelegramOwnerDeepLink] = useState<string | null>(null);
  const [signupPin, setSignupPin] = useState("");
  const signupPinRef = useRef("");
  const signupPartsRef = useRef<{
    code?: string;
    waba_id?: string;
    phone_number_id?: string;
  }>({});
  const signupSubmittingRef = useRef(false);
  const [metaSdkReady, setMetaSdkReady] = useState(false);
  const [signupStatus, setSignupStatus] = useState("");
  const [activeConversation, setActiveConversation] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [serviceForm, setServiceForm] = useState({
    name: "",
    description: "",
    duration_minutes: "60",
    price_naira: "",
  });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lifecycleStatus, setLifecycleStatus] = useState<LifecycleStatus["status"] | null>(null);
  const [lifecycleOnly, setLifecycleOnly] = useState(false);
  const [deactivationForm, setDeactivationForm] = useState({ confirmation: "", password: "" });
  const [reactivationForm, setReactivationForm] = useState({ confirmation: "", password: "" });

  const completeSignup = useCallback(async () => {
    const signup = signupPartsRef.current;
    if (
      !signup.code ||
      !signup.waba_id ||
      !signup.phone_number_id ||
      signupSubmittingRef.current
    ) {
      return;
    }
    if (!/^\d{6}$/.test(signupPinRef.current)) {
      setError("Enter a six-digit WhatsApp two-step verification PIN before connecting.");
      return;
    }
    signupSubmittingRef.current = true;
    setBusy(true);
    setError("");
    setSignupStatus("Completing secure WhatsApp connection…");
    try {
      const result = await api<Connection>("whatsapp/embedded-signup", {
        method: "POST",
        body: JSON.stringify({
          code: signup.code,
          waba_id: signup.waba_id,
          phone_number_id: signup.phone_number_id,
          two_step_pin: signupPinRef.current,
        }),
      });
      setConnection(result);
      setSignupStatus("Meta authorization saved. Finishing number registration in the background.");
    } catch (reason) {
      const pending = await api<Connection>("whatsapp/connection").catch(() => null);
      setConnection(pending);
      setError(reason instanceof Error ? reason.message : "WhatsApp onboarding failed");
      setSignupStatus(
        pending?.status === "pending"
          ? "Meta authorized the number. Complete the remaining registration step with Retry connection."
          : "Connection was not completed. Restart Embedded Signup and try again.",
      );
    } finally {
      signupSubmittingRef.current = false;
      signupPartsRef.current = {};
      setBusy(false);
    }
  }, []);

  function launchEmbeddedSignup() {
    const appId = process.env.NEXT_PUBLIC_META_APP_ID;
    const configId = process.env.NEXT_PUBLIC_META_EMBEDDED_SIGNUP_CONFIG_ID;
    const graphVersion = process.env.NEXT_PUBLIC_META_GRAPH_API_VERSION;
    if (!appId || !configId || !graphVersion || !window.FB || !metaSdkReady) {
      setError("Meta Embedded Signup is not configured. Check the frontend Meta environment variables.");
      return;
    }
    if (!/^\d{6}$/.test(signupPin)) {
      setError("Choose a six-digit WhatsApp two-step verification PIN first.");
      return;
    }
    signupPartsRef.current = {};
    setError("");
    setSignupStatus("Waiting for you to complete Meta's secure signup window…");
    const solutionId = process.env.NEXT_PUBLIC_META_SOLUTION_ID;
    const extras = solutionId ? { setup: { solutionID: solutionId } } : {};
    window.FB.login(
      (response) => {
        const code = response.authResponse?.code;
        if (!code) {
          setSignupStatus("Meta signup did not return an authorization code. Start again.");
          return;
        }
        signupPartsRef.current = { ...signupPartsRef.current, code };
        void completeSignup();
      },
      {
        config_id: configId,
        auth_type: "rerequest",
        response_type: "code",
        override_default_response_type: true,
        extras,
      },
    );
  }

  async function disableWhatsAppConnection() {
    if (!window.confirm("Disable SmeOps messaging for this WhatsApp number?")) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<Connection>("whatsapp/connection/disconnect", {
        method: "POST",
        body: "{}",
      });
      setConnection(result);
      setNotice("SmeOps messaging has been disabled for this number.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not disable WhatsApp connection");
    } finally {
      setBusy(false);
    }
  }

  async function retryWhatsAppConnection() {
    setBusy(true);
    setError("");
    try {
      const result = await api<Connection>("whatsapp/connection/complete", {
        method: "POST",
        body: "{}",
      });
      setConnection(result);
      setSignupStatus("Connection retry queued. Waiting for the worker to finish registration.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Connection retry failed");
      const pending = await api<Connection>("whatsapp/connection").catch(() => null);
      setConnection(pending);
    } finally {
      setBusy(false);
    }
  }

  const loadDashboard = useCallback(async () => {
    setError("");
    const [serviceData, appointmentData, hourData, conversationData, connectionData] =
      await Promise.all([
        api<Service[]>("services"),
        api<Appointment[]>("appointments?limit=100"),
        api<BusinessHour[]>("business-hours"),
        api<Conversation[]>("whatsapp/conversations?limit=100"),
        api<Connection>("whatsapp/connection"),
      ]);
    setServices(serviceData);
    setAppointments(appointmentData);
    setHoursConfigured(hourData.length === 7);
    setHours(
      hourData.length === 7
        ? hourData
        : weekdays.map((_, weekday) => ({
            weekday,
            is_closed: weekday >= 5,
            opens_at: weekday >= 5 ? null : "09:00:00",
            closes_at: weekday >= 5 ? null : "17:00:00",
          })),
    );
    setConversations(conversationData);
    setConnection(connectionData);
    const [ownerStatus, bookingStatus] = await Promise.all([
      api<TelegramOwnerStatus>("telegram/owner-link").catch(() => ({ linked: false, status: "unavailable" })),
      api<TelegramBookingStatus>("telegram/booking-link").catch(() => ({ connected: false, booking_link: null })),
    ]);
    setTelegramOwner(ownerStatus);
    setTelegramBooking(bookingStatus);
    if (conversationData.length > 0) {
      const selected =
        activeConversation && conversationData.some((item) => item.id === activeConversation)
          ? activeConversation
          : conversationData[0].id;
      setActiveConversation(selected);
      const thread = await api<ConversationMessage[]>(
        `whatsapp/conversations/${selected}/messages?limit=100`,
      );
      setMessages(thread);
    } else {
      setActiveConversation(null);
      setMessages([]);
    }
  }, [activeConversation]);

  useEffect(() => {
    const appId = process.env.NEXT_PUBLIC_META_APP_ID;
    const graphVersion = process.env.NEXT_PUBLIC_META_GRAPH_API_VERSION;
    if (!appId || !graphVersion) return;

    const initializeSdk = () => {
      if (!window.FB) return;
      window.FB.init({
        appId,
        cookie: true,
        xfbml: false,
        version: graphVersion,
      });
      setMetaSdkReady(true);
    };

    if (window.FB) {
      initializeSdk();
      return;
    }

    const existing = document.getElementById("facebook-jssdk") as HTMLScriptElement | null;
    if (existing) {
      existing.addEventListener("load", initializeSdk, { once: true });
      return () => existing.removeEventListener("load", initializeSdk);
    }
    const script = document.createElement("script");
    script.id = "facebook-jssdk";
    script.src = "https://connect.facebook.net/en_US/sdk.js";
    script.async = true;
    script.defer = true;
    script.onload = initializeSdk;
    script.onerror = () => setError("Meta JavaScript SDK could not be loaded.");
    document.body.appendChild(script);
    return () => {
      script.onload = null;
    };
  }, []);

  useEffect(() => {
    const handleMetaMessage = (event: MessageEvent) => {
      let hostname = "";
      try {
        hostname = new URL(event.origin).hostname;
      } catch {
        return;
      }
      if (!(hostname === "facebook.com" || hostname.endsWith(".facebook.com"))) return;
      if (typeof event.data !== "string") return;

      let payload: EmbeddedSignupMessage;
      try {
        payload = JSON.parse(event.data) as EmbeddedSignupMessage;
      } catch {
        return;
      }
      if (payload.type !== "WA_EMBEDDED_SIGNUP") return;

      if (payload.event === "FINISH") {
        const wabaId = payload.data?.waba_id;
        const phoneNumberId = payload.data?.phone_number_id;
        if (!wabaId || !phoneNumberId) {
          setError("Meta completed signup without returning the WABA and phone number IDs.");
          return;
        }
        signupPartsRef.current = {
          ...signupPartsRef.current,
          waba_id: wabaId,
          phone_number_id: phoneNumberId,
        };
        void completeSignup();
      } else if (payload.event === "CANCEL") {
        setSignupStatus("Meta signup was cancelled. You can start again when ready.");
      } else if (payload.event === "ERROR") {
        setError(payload.data?.error_message || "Meta reported an Embedded Signup error.");
      } else if (payload.event === "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING") {
        setError("WhatsApp Business App coexistence onboarding is not enabled for this pilot.");
      }
    };

    window.addEventListener("message", handleMetaMessage);
    return () => window.removeEventListener("message", handleMetaMessage);
  }, [completeSignup]);

  useEffect(() => {
    if (!user || connection?.status !== "pending") return;
    let active = true;
    let attempts = 0;
    const timer = window.setInterval(async () => {
      attempts += 1;
      const current = await api<Connection>("whatsapp/connection").catch(() => null);
      if (!active) return;
      if (current) {
        setConnection(current);
        if (current.status === "active") {
          setSignupStatus("WhatsApp is connected and ready for inbound messages.");
          setNotice("WhatsApp Business account connected.");
          window.clearInterval(timer);
          return;
        }
        if (current.onboarding_error_code) {
          setSignupStatus(
            `Meta onboarding needs attention (${current.onboarding_error_code}). Retry or restart the connection.`,
          );
        }
      }
      if (attempts >= 20) {
        window.clearInterval(timer);
        setSignupStatus(
          "Connection is still pending. Check worker health, then retry if the connection has not completed.",
        );
      }
    }, 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [user, connection?.status]);

  useEffect(() => {
    if (!user || telegramOwner.status !== "pending") return;
    let active = true;
    const timer = window.setInterval(async () => {
      const current = await api<TelegramOwnerStatus>("telegram/owner-link").catch(() => null);
      if (!active || !current) return;
      setTelegramOwner(current);
      if (current.linked) {
        setTelegramOwnerDeepLink(null);
        setNotice("Telegram owner alerts are connected.");
        window.clearInterval(timer);
      }
    }, 4000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [user, telegramOwner.status]);

  useEffect(() => {
    let mounted = true;
    const restoreSession = async () => {
      try {
        const identity = await api<User>("auth/me");
        const lifecycle = await api<LifecycleStatus>("account/lifecycle").catch(() => null);
        if (!mounted) return;
        if (lifecycle?.status === "deactivated") {
          setLifecycleStatus("deactivated");
          setLifecycleOnly(true);
          setUser(null);
        } else {
          setUser(identity);
          if (lifecycle) setLifecycleStatus(lifecycle.status);
        }
      } catch {
        const lifecycle = await api<LifecycleStatus>("account/lifecycle").catch(() => null);
        if (!mounted) return;
        if (lifecycle?.status === "deactivated") {
          setLifecycleStatus("deactivated");
          setLifecycleOnly(true);
        } else {
          try {
            const available = await api<Workspace[]>("auth/workspaces");
            if (mounted) {
              setWorkspaces(available);
              setWorkspaceSelectionOpen(true);
            }
          } catch {
            if (mounted) {
              setWorkspaces([]);
              setWorkspaceSelectionOpen(false);
            }
          }
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };
    void restoreSession();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    let mounted = true;
    loadDashboard()
      .catch((reason: unknown) => {
        if (mounted) setError(reason instanceof Error ? reason.message : "Unable to load dashboard");
      });
    return () => {
      mounted = false;
    };
  }, [user, loadDashboard]);

  const upcomingAppointments = useMemo(
    () =>
      appointments
        .filter((item) => item.status === "confirmed" && new Date(item.starts_at) >= new Date())
        .sort((a, b) => a.starts_at.localeCompare(b.starts_at)),
    [appointments],
  );

  const openConversations = useMemo(
    () => conversations.filter((item) => item.status === "human_required").length,
    [conversations],
  );

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(authMode === "login" ? "auth/login" : "auth/register", {
        method: "POST",
        body: JSON.stringify(
          authMode === "login"
            ? { email: authForm.email, password: authForm.password }
            : {
                business_name: authForm.business_name,
                email: authForm.email,
                password: authForm.password,
                business_timezone: authForm.business_timezone,
              },
        ),
      });
      const available = await api<Workspace[]>("auth/workspaces");
      setWorkspaces(available);
      setWorkspaceSelectionOpen(true);
      setUser(null);
      setNotice(authMode === "register" ? "Account created. Select your new business workspace." : "Signed in. Select a business workspace.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  async function selectWorkspace(workspace: Workspace) {
    setBusy(true);
    setError("");
    try {
      await api("auth/select-workspace", {
        method: "POST",
        body: JSON.stringify({ tenant_id: workspace.tenant_id }),
      });
      const lifecycle = await api<LifecycleStatus>("account/lifecycle").catch(() => null);
      if (lifecycle?.status === "deactivated") {
        setLifecycleStatus("deactivated");
        setLifecycleOnly(true);
        setUser(null);
        setNotice("This business is deactivated. Only its restricted lifecycle actions are available.");
        return;
      }
      const identity = await api<User>("auth/me");
      setLifecycleStatus(lifecycle?.status ?? "active");
      setUser(identity);
      setWorkspaces([]);
      setWorkspaceSelectionOpen(false);
      setTab("overview");
      setNotice(`Switched to ${workspace.business_name}.`);
    } catch (reason) {
      const lifecycle = await api<LifecycleStatus>("account/lifecycle").catch(() => null);
      if (lifecycle?.status === "deactivated") {
        setLifecycleStatus("deactivated");
        setLifecycleOnly(true);
        setUser(null);
      } else {
        setError(reason instanceof Error ? reason.message : "Could not open this workspace");
      }
    } finally {
      setBusy(false);
    }
  }

  async function showWorkspaceChooser() {
    setBusy(true);
    setError("");
    try {
      setWorkspaces(await api<Workspace[]>("auth/workspaces"));
      setWorkspaceSelectionOpen(true);
      setUser(null);
      setServices([]);
      setAppointments([]);
      setConversations([]);
      setMessages([]);
      setConnection(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load workspaces");
    } finally {
      setBusy(false);
    }
  }

  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await api<Workspace>("auth/workspaces", {
        method: "POST",
        body: JSON.stringify({ business_name: workspaceName, business_timezone: "Africa/Lagos" }),
      });
      setWorkspaceName("");
      setWorkspaces(await api<Workspace[]>("auth/workspaces"));
      setNotice(`${created.business_name} created. Select it to continue.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create workspace");
    } finally {
      setBusy(false);
    }
  }

  async function connectTelegramOwner() {
    setBusy(true);
    setError("");
    try {
      const result = await api<TelegramOwnerStatus & { deep_link?: string }>("telegram/owner-link", { method: "POST", body: "{}" });
      setTelegramOwner(result);
      if (result.deep_link) {
        setTelegramOwnerDeepLink(result.deep_link);
        setNotice("Open the Telegram link below and press Start in the SmeOps bot to finish linking.");
      } else if (result.linked) {
        setNotice("Telegram owner alerts are already connected.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start Telegram connection");
    } finally {
      setBusy(false);
    }
  }

  async function disconnectTelegramOwner() {
    if (!window.confirm("Stop Telegram appointment alerts for this workspace?")) return;
    setBusy(true);
    try {
      await api("telegram/owner-link", { method: "DELETE" });
      setTelegramOwner({ linked: false, status: "disconnected" });
      setTelegramOwnerDeepLink(null);
      setNotice("Telegram owner alerts disconnected.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not disconnect Telegram");
    } finally {
      setBusy(false);
    }
  }

  async function createTelegramBookingLink() {
    setBusy(true);
    setError("");
    try {
      const result = await api<TelegramBookingStatus>("telegram/booking-link", { method: "POST", body: "{}" });
      setTelegramBooking(result);
      setNotice("Customer booking link is ready to copy and share.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create booking link");
    } finally {
      setBusy(false);
    }
  }

  async function submitDeactivation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (deactivationForm.confirmation !== "DEACTIVATE") return;
    setBusy(true);
    setError("");
    try {
      const result = await api<LifecycleTransitionResponse>("account/deactivate", {
        method: "POST",
        body: JSON.stringify({
          confirmation: deactivationForm.confirmation,
          password: deactivationForm.password,
          reason: "Owner initiated deactivation from the SmeOps dashboard",
        }),
      });
      setLifecycleStatus(result.status);
      setDeactivationForm({ confirmation: "", password: "" });
      setLifecycleOnly(true);
      setUser(null);
      setServices([]);
      setAppointments([]);
      setConversations([]);
      setMessages([]);
      setConnection(null);
      setTelegramOwner({ linked: false, status: "disconnected" });
      setTelegramBooking({ connected: false, booking_link: null });
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "";
      setError(
        message === "Not found"
          ? "Account deactivation is currently unavailable. The backend safeguard rejected the request; your account remains active and no account data was changed."
          : message || "Could not deactivate this account",
      );
    } finally {
      setBusy(false);
      setDeactivationForm((current) => ({ ...current, password: "" }));
    }
  }

  async function submitReactivation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reactivationForm.confirmation !== "REACTIVATE") return;
    setBusy(true);
    setError("");
    try {
      const result = await api<LifecycleTransitionResponse>("account/reactivate", {
        method: "POST",
        body: JSON.stringify({
          confirmation: reactivationForm.confirmation,
          password: reactivationForm.password,
          reason: "Owner initiated reactivation from the SmeOps dashboard",
        }),
      });
      setLifecycleStatus(result.status);
      setLifecycleOnly(false);
      setReactivationForm({ confirmation: "", password: "" });
      try {
        const identity = await api<User>("auth/me");
        setUser(identity);
        setNotice("Your business account is active again. Dashboard access has been restored.");
      } catch {
        setError("Your account was reactivated, but this session could not be restored. Sign in again to continue.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not reactivate this account");
    } finally {
      setBusy(false);
      setReactivationForm((current) => ({ ...current, password: "" }));
    }
  }

  async function logout() {
    await api("auth/logout", { method: "POST" }).catch(() => undefined);
    setLifecycleOnly(false);
    setLifecycleStatus(null);
    setReactivationForm({ confirmation: "", password: "" });
    setUser(null);
    setWorkspaces([]);
    setWorkspaceSelectionOpen(false);
    setWorkspaceName("");
    setServices([]);
    setAppointments([]);
    setConversations([]);
    setMessages([]);
    setConnection(null);
    setTelegramOwner({ linked: false, status: "disconnected" });
    setTelegramOwnerDeepLink(null);
    setTelegramBooking({ connected: false, booking_link: null });
  }

  async function refresh() {
    setBusy(true);
    try {
      const lifecycle = await api<LifecycleStatus>("account/lifecycle").catch(() => null);
      if (lifecycle) {
        setLifecycleStatus(lifecycle.status);
        if (lifecycle.status === "deactivated") {
          setLifecycleOnly(true);
          setUser(null);
          return;
        }
      }
      await loadDashboard();
      setNotice("Workspace data refreshed.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Refresh failed");
    } finally {
      setBusy(false);
    }
  }

  async function createService(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api<Service>("services", {
        method: "POST",
        body: JSON.stringify({
          name: serviceForm.name,
          description: serviceForm.description || null,
          duration_minutes: Number(serviceForm.duration_minutes),
          price_minor: Math.round(Number(serviceForm.price_naira) * 100),
        }),
      });
      setServiceForm({ name: "", description: "", duration_minutes: "60", price_naira: "" });
      await loadDashboard();
      setNotice("Service added.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add service");
    } finally {
      setBusy(false);
    }
  }

  async function saveHours(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api<BusinessHour[]>("business-hours", {
        method: "PUT",
        body: JSON.stringify({ days: hours }),
      });
      setNotice("Opening hours saved.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save opening hours");
    } finally {
      setBusy(false);
    }
  }

  async function cancelAppointment(id: string) {
    if (!window.confirm("Cancel this appointment?")) return;
    setBusy(true);
    try {
      await api(`appointments/${id}/cancel`, { method: "POST", body: "{}" });
      await loadDashboard();
      setNotice("Appointment cancelled.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not cancel appointment");
    } finally {
      setBusy(false);
    }
  }

  async function selectConversation(id: string) {
    setActiveConversation(id);
    setError("");
    try {
      const thread = await api<ConversationMessage[]>(
        `whatsapp/conversations/${id}/messages?limit=100`,
      );
      setMessages(thread);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load conversation");
    }
  }

  async function resolveConversation(id: string) {
    setBusy(true);
    try {
      await api(`whatsapp/conversations/${id}/resolve`, { method: "POST", body: "{}" });
      await loadDashboard();
      setNotice("Conversation returned to the active queue.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not resolve conversation");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="loading-screen"><span className="brand-mark">S</span><p>Loading SmeOps…</p></main>;
  }

  if (lifecycleOnly && lifecycleStatus === "deactivated") {
    return (
      <main className="auth-shell">
        <section className="auth-aside">
          <div className="brand-lockup"><span className="brand-mark">S</span><span>SmeOps</span></div>
          <div className="auth-copy">
            <span className="eyebrow">ACCOUNT ACCESS</span>
            <h1>Your workspace is <em>paused.</em></h1>
            <p>Your appointments and customer records are preserved. Reactivate this business account to restore normal dashboard access.</p>
          </div>
          <div className="auth-footnote">Only the active owner can reactivate this account. <button type="button" className="text-button" onClick={logout}>Sign out</button></div>
        </section>
        <section className="auth-panel">
          <form className="auth-card lifecycle-form" onSubmit={submitReactivation}>
            <span className="pill pill-amber">Account deactivated</span>
            <h2>Your account is deactivated</h2>
            <p className="muted">This restricted screen is available only for account reactivation. Ordinary business operations remain unavailable until reactivation succeeds.</p>
            <label>Type REACTIVATE to confirm
              <input required autoComplete="off" value={reactivationForm.confirmation} onChange={(event) => setReactivationForm({ ...reactivationForm, confirmation: event.target.value })} placeholder="REACTIVATE" />
            </label>
            <label>Current account password
              <input required type="password" minLength={12} maxLength={128} autoComplete="current-password" value={reactivationForm.password} onChange={(event) => setReactivationForm({ ...reactivationForm, password: event.target.value })} placeholder="Enter your current password" />
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="button button-primary full-width" disabled={busy || reactivationForm.confirmation !== "REACTIVATE" || reactivationForm.password.length < 12}>
              {busy ? "Verifying…" : "Reactivate account"}
            </button>
            <p className="signup-status">Reactivation requires your current password and is protected by a persistent authentication rate limit.</p>
          </form>
        </section>
      </main>
    );
  }

  if (!user && workspaceSelectionOpen && !lifecycleOnly) {
    return (
      <main className="auth-shell">
        <section className="auth-aside">
          <div className="brand-lockup"><span className="brand-mark">S</span><span>SmeOps</span></div>
          <div className="auth-copy">
            <span className="eyebrow">YOUR BUSINESS WORKSPACES</span>
            <h1>One account, <em>many businesses.</em></h1>
            <p>Select the business you want to manage. Each workspace has separate operational data and access controls.</p>
          </div>
          <div className="auth-footnote">Business ID is displayed in each workspace.</div>
        </section>
        <section className="auth-panel">
          <div className="auth-card">
            <span className="eyebrow">WORKSPACE SELECTOR</span>
            <h2>Choose a business</h2>
            <p className="muted">Select a workspace to open its dashboard.</p>
            {error && <p className="form-error" role="alert">{error}</p>}
            <div className="stack-form">
              {workspaces.map((workspace) => (
                <button key={workspace.tenant_id} type="button" className="button button-quiet full-width" disabled={busy || (workspace.status !== "active" && workspace.role !== "owner")} onClick={() => void selectWorkspace(workspace)}>
                  <strong>{workspace.business_name}</strong>
                  <span>{workspace.business_id ?? "Business ID pending"} · {workspace.role} · {workspace.status}</span>
                </button>
              ))}
              {workspaces.length === 0 && <p className="muted">No business workspaces are currently available.</p>}
            </div>
            <form className="stack-form" onSubmit={createWorkspace}>
              <label>Create another business workspace
                <input required minLength={2} maxLength={160} value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} placeholder="Business name" />
              </label>
              <button className="button button-primary full-width" disabled={busy || workspaceName.trim().length < 2}>{busy ? "Please wait…" : "Create business"}</button>
            </form>
            <button type="button" className="text-button" onClick={logout}>Sign out</button>
          </div>
        </section>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="auth-shell">
        <section className="auth-aside">
          <div className="brand-lockup"><span className="brand-mark">S</span><span>SmeOps</span></div>
          <div className="auth-copy">
            <span className="eyebrow">BUSINESS OPERATIONS, SIMPLIFIED</span>
            <h1>Your business, <em>in rhythm.</em></h1>
            <p>Manage appointments, customer conversations and day-to-day operations from one workspace.</p>
          </div>
          <div className="auth-footnote">Built for service businesses in Nigeria.</div>
        </section>
        <section className="auth-panel">
          <form className="auth-card" onSubmit={submitAuth}>
            <span className="eyebrow">{authMode === "login" ? "WELCOME BACK" : "GET STARTED"}</span>
            <h2>{authMode === "login" ? "Sign in to your workspace" : "Create your business workspace"}</h2>
            <p className="muted">{authMode === "login" ? "Sign in with your email and password, then choose a business." : "Create your account and first business workspace."}</p>
            {authMode === "register" && (
              <label>Business name<input required minLength={2} value={authForm.business_name} onChange={(e) => setAuthForm({ ...authForm, business_name: e.target.value })} placeholder="e.g. Studio Ada" /></label>
            )}
            <label>Email address<input required type="email" value={authForm.email} onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })} placeholder="you@example.com" /></label>
            <label>Password<input required type="password" minLength={authMode === "register" ? 12 : 1} value={authForm.password} onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })} placeholder="Enter your password" /></label>
            {authMode === "register" && (
              <label>Business timezone<select value={authForm.business_timezone} onChange={(e) => setAuthForm({ ...authForm, business_timezone: e.target.value })}><option value="Africa/Lagos">Africa/Lagos (WAT)</option><option value="Africa/Accra">Africa/Accra (GMT)</option></select></label>
            )}
            {error && <p className="form-error">{error}</p>}
            <button className="button button-primary full-width" disabled={busy}>{busy ? "Please wait…" : authMode === "login" ? "Sign in" : "Create account"}</button>
            <p className="auth-switch">
              {authMode === "login" ? "New to SmeOps?" : "Already have a workspace?"}{" "}
              <button type="button" className="text-button" onClick={() => { setAuthMode(authMode === "login" ? "register" : "login"); setError(""); }}>
                {authMode === "login" ? "Create an account" : "Sign in"}
              </button>
            </p>
          </form>
        </section>
      </main>
    );
  }

  const nav: { id: Tab; label: string; icon: string }[] = [
    { id: "overview", label: "Overview", icon: "◫" },
    { id: "appointments", label: "Appointments", icon: "▦" },
    { id: "inbox", label: "WhatsApp inbox", icon: "◌" },
    { id: "services", label: "Services", icon: "✳" },
    { id: "hours", label: "Opening hours", icon: "◷" },
    { id: "whatsapp", label: "WhatsApp setup", icon: "↗" },
    { id: "telegram", label: "Telegram integration", icon: "➤" },
  ];
  if (user.role === "owner") {
    nav.push({ id: "account", label: "Account management", icon: "⚙" });
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup"><span className="brand-mark">S</span><span>SmeOps</span></div>
        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-card"><span className="workspace-avatar">B</span><span><strong>Business workspace</strong><small>{user.role} account</small></span><span className="chevron">⌄</span></div>
        <nav className="side-nav" aria-label="Main navigation">
          {nav.map((item) => (
            <button key={item.id} className={tab === item.id ? "nav-item active" : "nav-item"} onClick={() => setTab(item.id)}>
              <span className="nav-icon">{item.icon}</span>{item.label}
              {item.id === "inbox" && openConversations > 0 && <span className="nav-count">{openConversations}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="connection-mini"><span className={connection?.status === "active" ? "status-dot online" : "status-dot"} /><span>{connection?.status === "active" ? "WhatsApp connected" : "WhatsApp not connected"}</span></div>
          <div className="profile-row"><span className="profile-avatar">{user.email.slice(0, 1).toUpperCase()}</span><span className="profile-email">{user.email}</span><button className="icon-button" onClick={logout} aria-label="Sign out" title="Sign out">↪</button></div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div><span className="breadcrumb">Workspace</span><span className="breadcrumb-separator">/</span><strong>{nav.find((item) => item.id === tab)?.label}</strong></div>
          <div className="topbar-actions"><span className="timezone-chip">{user.business_name} · {user.business_id ?? "Business ID pending"}</span><span className="timezone-chip">WAT · Africa/Lagos</span><button className="button button-quiet" onClick={() => void showWorkspaceChooser()} disabled={busy}>Switch workspace</button><button className="button button-quiet" onClick={refresh} disabled={busy}>↻ Refresh</button><button className="profile-avatar top-avatar" onClick={logout} title="Sign out">{user.email.slice(0, 1).toUpperCase()}</button></div>
        </header>

        <div className="page-content">
          {error && <div className="alert alert-error" role="alert"><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
          {notice && <div className="alert alert-success"><span>{notice}</span><button onClick={() => setNotice("")}>×</button></div>}

          {tab === "overview" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">YOUR BUSINESS AT A GLANCE</span><h1>Good day</h1><p>Here is what is happening in your workspace.</p></div><button className="button button-primary" onClick={() => setTab("appointments")}>View appointments <span>→</span></button></div>
              <div className="stats-grid">
                <article className="stat-card"><span className="stat-label">Upcoming appointments</span><strong>{upcomingAppointments.length}</strong><small className="stat-foot">Confirmed bookings ahead</small><span className="stat-symbol">▦</span></article>
                <article className="stat-card"><span className="stat-label">Active services</span><strong>{services.length}</strong><small className="stat-foot">Available to customers</small><span className="stat-symbol">✳</span></article>
                <article className="stat-card"><span className="stat-label">Conversations</span><strong>{conversations.length}</strong><small className="stat-foot">WhatsApp customer threads</small><span className="stat-symbol">◌</span></article>
                <article className="stat-card"><span className="stat-label">Needs attention</span><strong>{openConversations}</strong><small className="stat-foot">Waiting for staff follow-up</small><span className="stat-symbol">!</span></article>
              </div>
              <div className="content-grid">
                <section className="panel"><div className="panel-heading"><div><h2>Next appointments</h2><p>Your upcoming confirmed bookings</p></div><button className="text-button" onClick={() => setTab("appointments")}>See all →</button></div>
                  {upcomingAppointments.slice(0, 5).length === 0 ? <EmptyState title="No upcoming appointments" body="Your confirmed bookings will appear here." /> : (
                    <div className="appointment-list">{upcomingAppointments.slice(0, 5).map((item) => <AppointmentRow key={item.id} item={item} onCancel={cancelAppointment} />)}</div>
                  )}
                </section>
                <section className="panel setup-panel"><div className="panel-heading"><div><h2>Workspace setup</h2><p>Complete these steps to go live</p></div></div>
                  <SetupStep done={services.length > 0} title="Add your services" detail="Set service names, duration and prices" onClick={() => setTab("services")} />
                  <SetupStep done={hoursConfigured} title="Set opening hours" detail="Tell customers when you are available" onClick={() => setTab("hours")} />
                  <SetupStep done={connection?.status === "active"} title="Connect WhatsApp" detail="Link your business number" onClick={() => setTab("whatsapp")} />
                </section>
              </div>
            </>
          )}

          {tab === "appointments" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">SCHEDULE</span><h1>Appointments</h1><p>View and manage customer bookings.</p></div><span className="count-chip">{appointments.length} total</span></div>
              <section className="panel">
                {appointments.length === 0 ? <EmptyState title="No appointments yet" body="Bookings created through WhatsApp will appear here." /> : (
                  <div className="table-wrap"><table><thead><tr><th>Customer</th><th>Service</th><th>Date & time</th><th>Contact</th><th>Status</th><th /></tr></thead><tbody>
                    {appointments.map((item) => {
                      const service = services.find((entry) => entry.id === item.service_id);
                      return <tr key={item.id}><td><strong>{item.customer_name}</strong><small className="cell-sub">{item.id.slice(0, 8).toUpperCase()}</small></td><td>{service?.name ?? "Service"}</td><td>{dateTime(item.starts_at)}</td><td>{item.customer_phone}</td><td><span className={item.status === "confirmed" ? "pill pill-green" : "pill"}>{item.status}</span></td><td>{item.status === "confirmed" && <button className="button button-danger-quiet" onClick={() => cancelAppointment(item.id)} disabled={busy}>Cancel</button>}</td></tr>;
                    })}
                  </tbody></table></div>
                )}
              </section>
            </>
          )}

          {tab === "inbox" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">CUSTOMER SUPPORT</span><h1>WhatsApp inbox</h1><p>Customer conversations and handoffs.</p></div><span className="count-chip">{conversations.length} conversations</span></div>
              <div className="inbox-layout">
                <section className="panel inbox-list">
                  {conversations.length === 0 ? <EmptyState title="Inbox is empty" body="New WhatsApp customer messages will appear here." /> : conversations.map((item) => (
                    <button key={item.id} className={activeConversation === item.id ? "conversation-item selected" : "conversation-item"} onClick={() => selectConversation(item.id)}>
                      <span className="conversation-avatar">{item.customer_phone.slice(-2)}</span><span className="conversation-copy"><strong>{item.customer_phone}</strong><small>{shortDate(item.last_inbound_at)}</small></span>
                      {item.status === "human_required" && <span className="pill pill-amber">Staff</span>}
                      {item.is_opted_out && <span className="pill">Opted out</span>}
                    </button>
                  ))}
                </section>
                <section className="panel thread-panel">
                  {activeConversation ? (
                    <>
                      <div className="thread-header"><div><strong>{conversations.find((item) => item.id === activeConversation)?.customer_phone}</strong><small>WhatsApp conversation</small></div>
                        {conversations.find((item) => item.id === activeConversation)?.status === "human_required" && <button className="button button-primary" onClick={() => resolveConversation(activeConversation)} disabled={busy}>Resolve handoff</button>}
                      </div>
                      <div className="message-list">
                        {[...messages].reverse().map((message) => <div key={message.id} className={message.direction === "outbound" ? "message-row outgoing" : "message-row incoming"}><div className="message-bubble"><p>{message.body ?? `[${message.message_type} message]`}</p><small>{dateTime(message.occurred_at)} · {message.direction === "outbound" ? message.delivery_status : "received"}</small></div></div>)}
                        {messages.length === 0 && <EmptyState title="No messages" body="This conversation has no message history." />}
                      </div>
                    </>
                  ) : <EmptyState title="Select a conversation" body="Choose a customer thread to read the message history." />}
                </section>
              </div>
            </>
          )}

          {tab === "services" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">YOUR CATALOGUE</span><h1>Services</h1><p>Manage the services customers can book.</p></div></div>
              <div className="content-grid service-grid">
                <section className="panel"><div className="panel-heading"><div><h2>Active services</h2><p>{services.length} services available</p></div></div>
                  {services.length === 0 ? <EmptyState title="No services configured" body="Add your first service to enable bookings." /> : <div className="service-list">{services.map((service) => <article className="service-card" key={service.id}><div className="service-icon">✳</div><div className="service-details"><strong>{service.name}</strong><p>{service.description || "No description"}</p><small>{service.duration_minutes} minutes</small></div><strong className="service-price">{money(service.price_minor)}</strong></article>)}</div>}
                </section>
                <section className="panel"><div className="panel-heading"><div><h2>Add a service</h2><p>Prices are entered in naira.</p></div></div>
                  <form className="stack-form" onSubmit={createService}>
                    <label>Service name<input required minLength={2} maxLength={120} value={serviceForm.name} onChange={(e) => setServiceForm({ ...serviceForm, name: e.target.value })} placeholder="e.g. Haircut" /></label>
                    <label>Description <span className="optional">Optional</span><textarea maxLength={1000} rows={3} value={serviceForm.description} onChange={(e) => setServiceForm({ ...serviceForm, description: e.target.value })} placeholder="Briefly describe the service" /></label>
                    <div className="form-row"><label>Duration (minutes)<input type="number" min="5" max="480" step="5" required value={serviceForm.duration_minutes} onChange={(e) => setServiceForm({ ...serviceForm, duration_minutes: e.target.value })} /></label><label>Price (₦)<input type="number" min="0" step="0.01" required value={serviceForm.price_naira} onChange={(e) => setServiceForm({ ...serviceForm, price_naira: e.target.value })} placeholder="15000" /></label></div>
                    <button className="button button-primary full-width" disabled={busy}>Add service</button>
                  </form>
                </section>
              </div>
            </>
          )}

          {tab === "hours" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">AVAILABILITY</span><h1>Opening hours</h1><p>Set the hours used by the WhatsApp booking assistant.</p></div></div>
              <section className="panel hours-panel"><form onSubmit={saveHours}>
                {hours.map((day) => <div className="hours-row" key={day.weekday}><strong>{weekdays[day.weekday]}</strong><label className="toggle-label"><input type="checkbox" checked={!day.is_closed} onChange={(e) => setHours((current) => current.map((item) => item.weekday === day.weekday ? { ...item, is_closed: !e.target.checked, opens_at: e.target.checked ? item.opens_at || "09:00:00" : null, closes_at: e.target.checked ? item.closes_at || "17:00:00" : null } : item))} /><span>Open</span></label>
                  {day.is_closed ? <span className="closed-label">Closed</span> : <div className="time-inputs"><input type="time" required value={(day.opens_at ?? "09:00:00").slice(0, 5)} onChange={(e) => setHours((current) => current.map((item) => item.weekday === day.weekday ? { ...item, opens_at: `${e.target.value}:00` } : item))} /><span>to</span><input type="time" required value={(day.closes_at ?? "17:00:00").slice(0, 5)} onChange={(e) => setHours((current) => current.map((item) => item.weekday === day.weekday ? { ...item, closes_at: `${e.target.value}:00` } : item))} /></div>}
                </div>)}
                <div className="hours-footer"><span className="muted">Times are interpreted in Africa/Lagos unless your workspace timezone is changed.</span><button className="button button-primary" disabled={busy}>Save opening hours</button></div>
              </form></section>
            </>
          )}


          {tab === "telegram" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">SHARED PLATFORM BOT</span><h1>Telegram integration</h1><p>Connect your owner account and share a dedicated booking link with customers.</p></div></div>
              <div className="content-grid">
                <section className="panel whatsapp-panel">
                  <div className="whatsapp-illustration">➤</div>
                  <div className="whatsapp-copy">
                    <span className={telegramOwner.linked ? "pill pill-green" : "pill pill-amber"}>{telegramOwner.linked ? "Connected" : telegramOwner.status === "pending" ? "Linking" : "Not connected"}</span>
                    <h2>Owner appointment alerts</h2>
                    <p>Use the SmeOps platform bot. No BotFather setup or bot token is required. After opening Telegram, press Start to link this owner account.</p>
                    {telegramOwner.linked
                      ? <><p className="muted">Linked {telegramOwner.linked_at ? dateTime(telegramOwner.linked_at) : "successfully"}.</p><button className="button button-danger-quiet" onClick={disconnectTelegramOwner} disabled={busy}>Disconnect alerts</button></>
                      : <><button className="button button-primary" onClick={connectTelegramOwner} disabled={busy}>{telegramOwner.status === "pending" ? "Generate a fresh Telegram link" : "Connect Telegram"}</button>{telegramOwnerDeepLink && <a className="button button-quiet" href={telegramOwnerDeepLink} target="_blank" rel="noopener noreferrer">Open Telegram and press Start</a>}</>}
                  </div>
                </section>
                <section className="panel whatsapp-panel">
                  <div className="whatsapp-illustration">↗</div>
                  <div className="whatsapp-copy">
                    <span className={telegramBooking.booking_link ? "pill pill-green" : "pill pill-amber"}>{telegramBooking.booking_link ? "Booking link ready" : "Not configured"}</span>
                    <h2>Customer booking link</h2>
                    <p>This unique link opens the shared SmeOps bot with your business selected. Customers do not need to search for your business or choose from a list.</p>
                    {telegramBooking.booking_link ? (
                      <div className="connection-details">
                        <label>Share this link<input readOnly value={telegramBooking.booking_link} onFocus={(event) => event.currentTarget.select()} /></label>
                        <button className="button button-primary" onClick={() => void navigator.clipboard.writeText(telegramBooking.booking_link ?? "").then(() => setNotice("Booking link copied.")).catch(() => setError("Clipboard access was denied. Select and copy the link manually."))}>Copy booking link</button>
                        <button className="button button-quiet" onClick={createTelegramBookingLink} disabled={busy}>Regenerate link</button>
                      </div>
                    ) : <button className="button button-primary" onClick={createTelegramBookingLink} disabled={busy}>Create customer booking link</button>}
                  </div>
                </section>
              </div>
              <div className="notice-panel"><strong>How it works</strong><p>Owner alerts and customer booking links are separate. A booking link only selects your business for a customer chat; it does not grant access to your dashboard or owner notifications.</p></div>
            </>
          )}

          {tab === "account" && user.role === "owner" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">OWNER CONTROLS</span><h1>Account management</h1><p>Manage the lifecycle of this business workspace.</p></div><span className={lifecycleStatus === "active" ? "pill pill-green" : "pill pill-amber"}>{lifecycleStatus === "active" ? "Active account" : lifecycleStatus === "deactivated" ? "Deactivated" : "Status unavailable"}</span></div>
              <section className="panel lifecycle-card">
                <div className="panel-heading"><div><h2>Business account status</h2><p>The backend remains authoritative for every lifecycle transition.</p></div></div>
                <div className="lifecycle-status-row"><span className={lifecycleStatus === "active" ? "status-dot online" : "status-dot"} /><strong>{lifecycleStatus === "active" ? "Your account is active" : lifecycleStatus === "deactivated" ? "Your account is deactivated" : "Account status could not be loaded"}</strong></div>
                <div className="lifecycle-warning"><strong>Your business data is preserved.</strong><p>Deactivation does not delete appointments, customer records, services or business history. Appointments already committed before deactivation remain in place, and their eligible confirmation and customer notifications continue under the backend delivery policy. New business operations are restricted while the account is deactivated.</p></div>
              </section>
              {lifecycleStatus === "active" && (
                <section className="panel lifecycle-card lifecycle-danger-zone">
                  <div className="panel-heading"><div><h2>Deactivate business account</h2><p>This is a reversible account-state change, not account deletion.</p></div></div>
                  <p className="muted">After successful deactivation, normal dashboard access will end. You will retain access to the restricted reactivation screen. Existing appointments and customer records will not be deleted.</p>
                  <form className="lifecycle-form" onSubmit={submitDeactivation}>
                    <label>Type DEACTIVATE to confirm
                      <input required autoComplete="off" value={deactivationForm.confirmation} onChange={(event) => setDeactivationForm({ ...deactivationForm, confirmation: event.target.value })} placeholder="DEACTIVATE" />
                    </label>
                    <label>Current account password
                      <input required type="password" minLength={12} maxLength={128} autoComplete="current-password" value={deactivationForm.password} onChange={(event) => setDeactivationForm({ ...deactivationForm, password: event.target.value })} placeholder="Re-enter your current password" />
                    </label>
                    <button className="button button-danger-quiet lifecycle-submit" disabled={busy || deactivationForm.confirmation !== "DEACTIVATE" || deactivationForm.password.length < 12}>
                      {busy ? "Verifying…" : "Deactivate business account"}
                    </button>
                  </form>
                  <p className="signup-status">The server requires exact confirmation, fresh password verification and lifecycle safeguards. If the deactivation feature is still disabled by the platform safeguard, this request will be rejected without changing the account.</p>
                </section>
              )}
            </>
          )}

          {tab === "whatsapp" && (
            <>
              <div className="page-heading"><div><span className="eyebrow">CHANNEL CONNECTION</span><h1>WhatsApp setup</h1><p>Connect the number customers will use to contact your business.</p></div></div>
              <section className="panel whatsapp-panel">
                <div className="whatsapp-illustration">◌</div>
                <div className="whatsapp-copy"><span className={connection?.status === "active" ? "pill pill-green" : "pill pill-amber"}>{connection?.status === "active" ? "Connected" : "Not connected"}</span>
                  <h2>{connection?.status === "active" ? "Your WhatsApp channel is connected" : "Connect your WhatsApp Business account"}</h2>
                  <p>{connection?.status === "active" ? "Inbound messages can be received and processed by your SmeOps assistant." : "Complete Meta Embedded Signup to connect your WhatsApp Business number. Your access token will be exchanged and stored securely by the backend."}</p>
                  {connection?.status === "active" ? (
                    <div className="connection-details">
                      <span>Business number</span><strong>{connection.display_phone_number ?? connection.phone_number_id}</strong>
                      <span>Verified name</span><strong>{connection.verified_name ?? "Not returned by Meta"}</strong>
                      <span>WhatsApp Business Account</span><strong>{connection.business_account_id}</strong>
                      {connection.token_expires_at && <><span>Token expiry</span><strong>{dateTime(connection.token_expires_at)}</strong></>}
                      <button className="button button-danger-quiet disconnect-button" onClick={disableWhatsAppConnection} disabled={busy}>Disable connection</button>
                    </div>
                  ) : connection?.status === "pending" ? (
                    <div className="stack-form embedded-form">
                      <p className="muted">Your Meta authorization is saved. Complete the remaining registration step.</p>
                      {connection.onboarding_error_code && <p className="form-error">Meta error reference: {connection.onboarding_error_code}</p>}
                      <button className="button button-primary" onClick={retryWhatsAppConnection} disabled={busy}>Retry connection</button>
                      <label>Use a different six-digit PIN to restart onboarding
                        <input
                          inputMode="numeric"
                          pattern="[0-9]{6}"
                          maxLength={6}
                          type="password"
                          autoComplete="off"
                          value={signupPin}
                          onChange={(event) => {
                            const nextPin = event.target.value.replace(/\D/g, "").slice(0, 6);
                            signupPinRef.current = nextPin;
                            setSignupPin(nextPin);
                          }}
                          placeholder="New 6-digit PIN"
                        />
                      </label>
                      <button className="button button-quiet" onClick={launchEmbeddedSignup} disabled={busy || !metaSdkReady || signupPin.length !== 6}>Restart Embedded Signup</button>
                    </div>
                  ) : (
                    <div className="stack-form embedded-form">
                      <label>Choose a six-digit WhatsApp PIN
                        <input
                          inputMode="numeric"
                          pattern="[0-9]{6}"
                          maxLength={6}
                          type="password"
                          autoComplete="off"
                          value={signupPin}
                          onChange={(event) => {
                            const nextPin = event.target.value.replace(/\D/g, "").slice(0, 6);
                            signupPinRef.current = nextPin;
                            setSignupPin(nextPin);
                          }}
                          placeholder="6-digit PIN"
                        />
                      </label>
                      <p className="muted">This PIN enables WhatsApp two-step verification. It is encrypted by the backend and never returned to the browser after submission.</p>
                      <button className="button button-primary" onClick={launchEmbeddedSignup} disabled={busy || !metaSdkReady || signupPin.length !== 6}>
                        {metaSdkReady ? "Continue with Meta" : "Loading Meta signup…"}
                      </button>
                    </div>
                  )}
                  {signupStatus && <p className="signup-status">{signupStatus}</p>}
                </div>
              </section>
              <div className="notice-panel"><strong>Before connecting</strong><p>Use a business-owned number and complete the Meta Business verification and app review requirements. Never paste an access token into this dashboard.</p></div>
            </>
          )}
        </div>
      </section>
    </main>
  );
}

function AppointmentRow({ item, onCancel }: { item: Appointment; onCancel: (id: string) => void }) {
  return <div className="appointment-row"><div className="appointment-date"><strong>{new Date(item.starts_at).toLocaleDateString("en-NG", { day: "2-digit", timeZone: "Africa/Lagos" })}</strong><small>{new Date(item.starts_at).toLocaleDateString("en-NG", { month: "short", timeZone: "Africa/Lagos" })}</small></div><div className="appointment-customer"><strong>{item.customer_name}</strong><small>{item.customer_phone}</small></div><div className="appointment-time">{dateTime(item.starts_at)}</div><span className="pill pill-green">Confirmed</span><button className="button button-danger-quiet" onClick={() => onCancel(item.id)}>Cancel</button></div>;
}

function SetupStep({ done, title, detail, onClick }: { done: boolean; title: string; detail: string; onClick: () => void }) {
  return <button className="setup-step" onClick={onClick}><span className={done ? "step-check done" : "step-check"}>{done ? "✓" : ""}</span><span><strong>{title}</strong><small>{detail}</small></span><span className="setup-arrow">→</span></button>;
}

function EmptyState({ title, body }: { title: string; body: string }) {
  return <div className="empty-state"><span className="empty-symbol">◌</span><strong>{title}</strong><p>{body}</p></div>;
}
