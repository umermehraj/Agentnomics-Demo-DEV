// BenefitBox.js
import { Sparkles } from "lucide-react";

export default function BenefitBox({ benefits = [] }) {
  if (!benefits.length) return null;

  return (
    <div className="border rounded-md p-4 mb-6 bg-white shadow-sm text-sm text-gray-700">
      <div className="flex items-center gap-2 mb-2 text-gray-800 font-medium">
        <Sparkles className="w-5 h-5 text-yellow-500" />
        <span>Benefits:</span>
      </div>
      <ul className="list-disc pl-5 space-y-1 text-gray-600">
        {benefits.map((benefit, i) => (
          <li key={i}>{benefit.trim()}</li>
        ))}
      </ul>
    </div>
  );
}
