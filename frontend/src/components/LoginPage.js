import { useState } from "react";
import { useNavigate } from "react-router-dom";
import logo from "../assets/logo.png";
import { API_BASE_URL } from "../config/api";
import { setAuthToken as setAuthTokenUtil } from "../utils/authClient";

export default function LoginPage({ onSuccess, infoMessage }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();

  const handleLogin = async (event) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });
      if (!res.ok) {
        throw new Error("Invalid credentials");
      }
      const data = await res.json();
      if (!data?.token) {
        throw new Error("Invalid login response");
      }
      setAuthTokenUtil(data.token);
      localStorage.setItem("authToken", data.token);
      localStorage.setItem("authenticated", "true");
      if (onSuccess) {
        onSuccess(data);
      } else {
        navigate("/home", { replace: true });
      }
    } catch (err) {
      setError("Invalid email or password. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-600 via-cyan-500 to-blue-700 relative overflow-hidden">
      <div className="absolute inset-0 opacity-30">
        <div className="absolute w-80 h-80 bg-white rounded-full mix-blend-overlay filter blur-3xl top-10 left-20 animate-pulse" />
        <div className="absolute w-96 h-96 bg-cyan-300 rounded-full mix-blend-overlay filter blur-3xl bottom-10 right-20 animate-pulse" />
      </div>

      <div className="relative z-10 bg-white/90 backdrop-blur-xl shadow-2xl rounded-3xl p-8 w-full max-w-md border border-white/40">
        <div className="flex flex-col items-center mb-6">
          <div className="p-[3px] rounded-2xl bg-gradient-to-r from-white/60 via-cyan-300/60 to-blue-400/60 shadow-lg flex items-center justify-center">
            <div className="bg-white/80 backdrop-blur-xl rounded-2xl p-3 flex items-center justify-center">
              <img src={logo} alt="Agentnomics Logo" className="w-12 h-12 object-contain" />
            </div>
          </div>
          <h1 className="mt-4 text-3xl font-extrabold text-transparent bg-clip-text bg-gradient-to-r from-blue-600 to-cyan-500">
            Agentnomics
          </h1>
          <p className="text-gray-500 mt-1 text-sm">Secure Access Portal</p>
        </div>

        <form onSubmit={handleLogin} className="space-y-5">
          <div>
            <label className="block text-sm font-semibold text-gray-700 mb-1">Email</label>
            <input
              type="email"
              placeholder="user@agentnomics.local"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-4 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              autoComplete="email"
              required
            />
          </div>

          <div>
            <label className="block text-sm font-semibold text-gray-700 mb-1">Password</label>
            <input
              type="password"
              placeholder="Enter password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-gray-300 px-4 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              autoComplete="current-password"
              required
            />
          </div>

          {infoMessage && !error && (
            <p className="text-indigo-600 text-sm text-center">{infoMessage}</p>
          )}
          {error && <p className="text-red-500 text-sm text-center">{error}</p>}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-lg font-semibold text-white bg-gradient-to-r from-blue-600 to-cyan-500 hover:opacity-90 shadow-md transition-all disabled:opacity-60"
          >
            {submitting ? "Signing in..." : "Enter Dashboard"}
          </button>
        </form>

        <p className="mt-2 text-center text-xs text-gray-400">
          (c) {new Date().getFullYear()} Agentnomics. All rights reserved.
        </p>
      </div>
    </div>
  );
}
