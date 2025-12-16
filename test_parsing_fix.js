// Test script to verify the parsing logic handles malformed data correctly

// Simulate the malformed stored content from the database
const malformedStoredContent = `[{"content": "{\\"response_type\\": \\"multi\\", \\"responses\\": [{\\"type\\": \\"text\\", \\"content\\": \\"Test summary\\"}, {\\"type\\": \\"echart\\", \\"title\\": \\"Test Chart\\", \\"option\\": {\\"xAxis\\": {\\"type\\": \\"category\\", \\"data\\": [\\"A\\", \\"B\\"]}, \\"yAxis\\": {\\"type\\": \\"value\\"}, \\"series\\": [{\\"type\\": \\"bar\\", \\"data\\": [10, 20]}]}}]}"}]`;

// Simulate the correct stored content format
const correctStoredContent = `[{"type": "text", "content": "Test summary"}, {"type": "echart", "title": "Test Chart", "option": {"xAxis": {"type": "category", "data": ["A", "B"]}, "yAxis": {"type": "value"}, "series": [{"type": "bar", "data": [10, 20]}]}}]`;

// The parsing logic from DashTiles.js
function parseStoredContent(storedContentString) {
  try {
    const storedResponses = JSON.parse(storedContentString);

    // Handle different response formats
    let normalizedResponses = [];

    if (Array.isArray(storedResponses)) {
      // Check if this is the malformed format: [{"content": "{...}"}]
      if (storedResponses.length > 0 && storedResponses[0].content && typeof storedResponses[0].content === 'string') {
        // This is malformed - try to parse the nested JSON
        try {
          const nestedData = JSON.parse(storedResponses[0].content);
          if (nestedData.response_type === "multi" && Array.isArray(nestedData.responses)) {
            normalizedResponses = nestedData.responses;
          } else {
            // Fallback to original if nested parse fails
            normalizedResponses = storedResponses;
          }
        } catch (nestedParseError) {
          console.warn("Failed to parse nested JSON content:", nestedParseError);
          normalizedResponses = storedResponses;
        }
      } else {
        // This is the correct format: direct array of responses
        normalizedResponses = storedResponses;
      }
    } else {
      // Single response object - wrap in array
      normalizedResponses = [storedResponses];
    }

    return normalizedResponses;
  } catch (parseError) {
    console.warn("Failed to parse stored content:", parseError);
    return [];
  }
}

// Test malformed content
console.log("Testing malformed content:");
const malformedResult = parseStoredContent(malformedStoredContent);
console.log("Result:", JSON.stringify(malformedResult, null, 2));
console.log("Has echart?", malformedResult.some(r => r.type === "echart"));

console.log("\n" + "=".repeat(50) + "\n");

// Test correct content
console.log("Testing correct content:");
const correctResult = parseStoredContent(correctStoredContent);
console.log("Result:", JSON.stringify(correctResult, null, 2));
console.log("Has echart?", correctResult.some(r => r.type === "echart"));