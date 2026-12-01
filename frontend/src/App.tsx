import { useAuth } from "./context/AuthContext";
import LoginPage from "./pages/LoginPage";
import ChatPage from "./pages/ChatPage";

function App() {
  const { user, loading } = useAuth();

  if (loading) {
    return <div className="app-loading">Loading Docs Copilot...</div>;
  }

  if (!user) {
    return <LoginPage />;
  }

  return <ChatPage />;
}

export default App;
