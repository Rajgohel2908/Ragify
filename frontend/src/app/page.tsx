"use client";

import Navbar from "@/components/landing/Navbar";
import Hero from "@/components/landing/Hero";
import SocialProof from "@/components/landing/SocialProof";
import ProblemSolution from "@/components/landing/ProblemSolution";
import HowItWorks from "@/components/landing/HowItWorks";
import FeaturesGrid from "@/components/landing/FeaturesGrid";
import UseCases from "@/components/landing/UseCases";
import MagneticCTA from "@/components/landing/MagneticCTA";
import Footer from "@/components/landing/Footer";

export default function HomePage() {
  return (
    <div className="relative w-full min-h-screen bg-[#080808] text-[#F5F5F0] overflow-x-hidden selection:bg-[#C8F432] selection:text-black">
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
