import Navbar from "@/components/landing/Navbar";
import Hero from "@/components/landing/Hero";
import SocialProof from "@/components/landing/SocialProof";
import ProblemSolution from "@/components/landing/ProblemSolution";
import HowItWorks from "@/components/landing/HowItWorks";
import FeaturesGrid from "@/components/landing/FeaturesGrid";
import UseCases from "@/components/landing/UseCases";
import MagneticCTA from "@/components/landing/MagneticCTA";
import Footer from "@/components/landing/Footer";
import LandingSessionRedirect from "@/components/LandingSessionRedirect";

export default function HomePage() {
  return (
    <div className="relative w-full min-h-screen bg-obsidian text-fg overflow-x-hidden selection:bg-primary selection:text-primary-foreground">
      <LandingSessionRedirect />
      <Navbar />
      <Hero />
      <SocialProof />
      <ProblemSolution />
      <HowItWorks />
      <FeaturesGrid />
      <UseCases />
      <MagneticCTA />
      <Footer />
    </div>
  );
}
