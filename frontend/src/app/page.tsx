import Navbar from "@/components/landing/Navbar";
import Footer from "@/components/landing/Footer";
import LandingSessionRedirect from "@/components/LandingSessionRedirect";
import LandingSections from "@/components/landing/LandingSections";

export default function HomePage() {
  return (
    <div className="relative w-full min-h-screen bg-obsidian text-fg overflow-x-hidden selection:bg-primary selection:text-primary-foreground">
      <LandingSessionRedirect />
      <Navbar />
      <LandingSections />
      <Footer />
    </div>
  );
}
