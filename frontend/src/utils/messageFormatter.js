/**
 * Utilities for formatting messages and widget responses
 */

/**
 * Format a user message for display
 *
 * @param {string} content - The message content
 * @param {number} timestamp - Optional timestamp
 * @returns {Object} - Formatted user message
 */
export const formatUserMessage = (content, timestamp = Date.now()) => {
  return {
    content,
    isUser: true,
    timestamp,
  };
};

/**
 * Format an AI message for display
 *
 * @param {Object|string} response - The API response or content
 * @param {number} timestamp - Optional timestamp
 * @param {string} namespace - Optional agent namespace
 * @returns {Object} - Formatted AI message
 */
export const formatAIMessage = (
  response,
  timestamp = Date.now(),
  namespace = null,
) => {
  // Handle string responses (legacy or fallback content)
  if (typeof response === "string") {
    return {
      content: response,
      isUser: false,
      timestamp,
      namespace,
    };
  }

  // Handle widget-formatted responses
  if (response && typeof response === "object") {
    // If it's already in our widget format, ensure type is set
    if (response.type || (response.metadata && response.metadata.widgetType)) {
      // Ensure type field is populated from metadata if missing
      if (!response.type && response.metadata?.widgetType) {
        response.type = response.metadata.widgetType;
      }

      return {
        content: response,
        isUser: false,
        timestamp,
        namespace,
      };
    }

    // If it's an API response object with final_answer field
    if (response.final_answer) {
      return formatAIMessage(response.final_answer, timestamp, namespace);
    }
  }

  // Fallback for unexpected formats
  console.warn("Unexpected message format received");
  return {
    content:
      typeof response === "object"
        ? JSON.stringify(response, null, 2)
        : String(response),
    isUser: false,
    timestamp,
    namespace,
  };
};

/**
 * Parse a backend response into appropriately formatted messages
 *
 * @param {Object} response - The API response
 * @returns {Object} - The formatted message object
 */
export const parseResponse = (response) => {
  // Handle stringified JSON responses
  if (
    typeof response === "string" &&
    (response.startsWith("{") || response.startsWith("["))
  ) {
    try {
      response = JSON.parse(response);
    } catch (err) {
      console.error("Failed to parse response string:", err.message);
    }
  }

  // Fix stringified answer.data before processing
  if (response && typeof response === "object" && response.answer) {
    if (
      typeof response.answer?.data === "string" &&
      (response.answer.data.startsWith("[") ||
        response.answer.data.startsWith("{"))
    ) {
      try {
        const parsedData = JSON.parse(response.answer.data);
        // Automatically fix stringified data
        response.answer = {
          ...response.answer,
          data: parsedData,
        };
      } catch (err) {
        console.error("Failed to parse answer data:", err.message);
      }
    }
  }

  // Handle response with answer field (current API structure)
  if (response && response.answer) {
    // CRITICAL FIX: Check for already properly typed table widget first
    if (
      response.answer.type === "table" ||
      response.answer.metadata?.widgetType === "table"
    ) {
      // Ensure type is set explicitly
      if (!response.answer.type) {
        response.answer.type = "table";
      }

      // Ensure metadata contains the widgetType
      if (!response.answer.metadata) {
        response.answer.metadata = {};
      }

      response.answer.metadata.widgetType = "table";
      response.answer.metadata.forceRefresh = true;
      response.answer.metadata.freshData = true;
      response.answer.metadata.refreshTimestamp = new Date().toISOString();

      // Create a completely new object to ensure it's not referencing the old one
      const fixedTableWidget = {
        type: "table",
        data: response.answer.data,
        metadata: response.answer.metadata,
        fallback: response.answer.fallback || "Table data cannot be displayed",
      };

      return formatAIMessage(fixedTableWidget);
    }

    // Check if this is a table structure without explicit type
    if (response.answer.data && !response.answer.type) {
      // Check for table structure indicators: has both rows and either columns or headers
      const hasRows = Array.isArray(response.answer.data.rows);
      const hasColumns = Array.isArray(response.answer.data.columns);
      const hasHeaders = Array.isArray(response.answer.data.headers);

      // If it has table-like structure, transform it to a proper table widget
      if (hasRows && (hasColumns || hasHeaders)) {
        const tableWidget = {
          type: "table",
          data: response.answer.data,
          metadata: response.answer.metadata || {
            sortable: true,
            freshData: true,
            refreshTimestamp: new Date().toISOString(),
            widgetType: "table",
            title: "Table Data",
          },
          fallback:
            response.answer.fallback || "Table data cannot be displayed",
        };

        return formatAIMessage(tableWidget);
      }
      // Check if the answer.data itself IS the table structure (not nested)
      else if (hasRows || hasColumns || hasHeaders) {
        const tableWidget = {
          type: "table",
          data: response.answer.data,
          metadata: response.answer.metadata || {
            sortable: true,
            freshData: true,
            refreshTimestamp: new Date().toISOString(),
            widgetType: "table",
            title: "Table Data",
          },
          fallback:
            response.answer.fallback || "Table data cannot be displayed",
        };

        return formatAIMessage(tableWidget);
      }
    }

    // Check if answer IS the data (not nested in .data)
    if (!response.answer.data && !response.answer.type) {
      // Check for table structure indicators directly on the answer
      const hasRows = Array.isArray(response.answer.rows);
      const hasColumns = Array.isArray(response.answer.columns);
      const hasHeaders = Array.isArray(response.answer.headers);

      if (hasRows && (hasColumns || hasHeaders)) {
        const tableWidget = {
          type: "table",
          data: response.answer,
          metadata: {
            sortable: true,
            freshData: true,
            refreshTimestamp: new Date().toISOString(),
            widgetType: "table",
            title: "Table Data",
          },
          fallback: "Table data cannot be displayed",
        };

        return formatAIMessage(tableWidget);
      }
    }

    return formatAIMessage(response.answer);
  }

  // Handle standard widget-formatted responses
  if (response && response.final_answer) {
    return formatAIMessage(response.final_answer);
  }

  // Handle direct widget responses
  if (response && response.type) {
    return formatAIMessage(response);
  }

  // Legacy format handling - plain text
  if (response && typeof response === "string") {
    return formatAIMessage(response);
  }

  // Fallback for unknown formats
  console.warn("Unknown response format");
  return formatAIMessage({
    type: "text",
    data: "I received a response in an unexpected format. Please see the developer console for details.",
    fallback: JSON.stringify(response, null, 2),
  });
};

/**
 * Check if a message contains a widget
 *
 * @param {Object} message - The message object
 * @returns {boolean} - True if the message contains a widget
 */
export const hasWidget = (message) => {
  if (!message || typeof message !== "object") return false;

  if (
    message.content &&
    typeof message.content === "object" &&
    message.content.type
  ) {
    return true;
  }

  return false;
};

/**
 * Extract widget type from a message
 *
 * @param {Object} message - The message object
 * @returns {string|null} - The widget type or null
 */
export const getWidgetType = (message) => {
  if (hasWidget(message)) {
    return message.content.type;
  }
  return null;
};

const messageFormatter = {
  formatUserMessage,
  formatAIMessage,
  parseResponse,
  hasWidget,
  getWidgetType,
};

export default messageFormatter;
