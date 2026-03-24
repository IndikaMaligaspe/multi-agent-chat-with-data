import React, { useState, useEffect, useRef } from "react";
import PropTypes from "prop-types";
import Message from "./Message";
import WidgetContainer from "../widgets/WidgetContainer";
import DirectTableRenderer from "../widgets/DirectTableRenderer";
import "./AIMessage.css";

/**
 * AIMessage component for displaying AI responses with widget support
 */
const AIMessage = ({
  content,
  timestamp,
  onWidgetAction,
  namespace,
  messageId,
}) => {
  const [widgetError, setWidgetError] = useState(null);
  const [widgetTypeTransition, setWidgetTypeTransition] = useState(null);
  const prevContentRef = useRef(null);
  const prevWidgetTypeRef = useRef(null);

  // Track widget type changes for transition handling
  useEffect(() => {
    if (typeof content === "object" && content !== null && content.type) {
      // First check if the API already provided transition metadata
      if (content.metadata && content.metadata.widgetTransition) {
        setWidgetTypeTransition(content.metadata.widgetTransition);
      }
      // Fallback to local transition detection
      else if (
        prevWidgetTypeRef.current &&
        prevWidgetTypeRef.current !== content.type
      ) {
        setWidgetTypeTransition({
          from: prevWidgetTypeRef.current,
          to: content.type,
          timestamp: new Date().toISOString(),
          detectedLocally: true,
        });
      }

      // Update refs for next comparison
      prevContentRef.current = { ...content };
      prevWidgetTypeRef.current = content.type;
    }
  }, [content, messageId]);

  // Handle errors that bubble up from widgets
  const handleWidgetError = (error) => {
    // VULN-010: Only log message, not full error object
    console.error("Widget error:", error.message);
    setWidgetError(
      error.message || "An error occurred while displaying the widget",
    );
  };

  // Handle widget actions with agent namespace
  const handleWidgetAction = (actionType, data) => {
    if (onWidgetAction) {
      onWidgetAction(actionType, data, namespace);
    }
  };

  // Determine if content is a widget object or plain text
  let isWidget =
    typeof content === "object" && content !== null && content.type;

  // MAJOR SIMPLIFICATION - Ensure type field is present
  if (!isWidget && typeof content === "object" && content !== null) {
    // Fix 1: Use metadata.widgetType if available
    if (!content.type && content.metadata?.widgetType) {
      content.type = content.metadata.widgetType;
    }

    // Additional fix: If we have a type but no metadata.widgetType, set it
    if (content.type && !content.metadata?.widgetType) {
      if (!content.metadata) {
        content.metadata = {};
      }
      content.metadata.widgetType = content.type;
    }

    // Fix 2: Auto-detect table structures
    if (!content.type && content.data) {
      if (
        content.data.rows &&
        Array.isArray(content.data.rows) &&
        ((content.data.columns && Array.isArray(content.data.columns)) ||
          (content.data.headers && Array.isArray(content.data.headers)))
      ) {
        content.type = "table";
        if (!content.metadata) {
          content.metadata = {};
        }
        content.metadata.widgetType = "table";
      }
      // Check for aggregation structure
      else if (
        (typeof content.data.value === "number" ||
          typeof content.data.count === "number") &&
        (content.data.title || content.data.label)
      ) {
        content.type = "aggregation";
        if (!content.metadata) {
          content.metadata = {};
        }
        content.metadata.widgetType = "aggregation";
      }
    }

    // Reevaluate widget status
    isWidget = typeof content === "object" && content !== null && content.type;
  }

  // Surface any API-side processing errors without exposing sensitive details
  if (content?.processingError) {
    console.error("API processing error:", content.processingError.message);
  }

  return (
    <Message isUser={false} timestamp={timestamp} className="ai-message">
      {isWidget ? (
        <>
          {widgetError ? (
            <div className="widget-error">
              <p className="error-message">{widgetError}</p>
              {content.fallback && (
                <div className="widget-fallback">
                  <h4>Fallback Content:</h4>
                  <div className="fallback-content">{content.fallback}</div>
                </div>
              )}
            </div>
          ) : (
            <div className="widget-wrapper">
              {/* Direct rendering for table widgets */}
              {content.type === "table" &&
              content.data &&
              (content.data.rows ||
                content.data.columns ||
                content.data.headers) ? (
                <DirectTableRenderer data={content.data} />
              ) : content.type === "aggregation" && content.data ? (
                /* Simple direct rendering for aggregation widget */
                <div
                  className="direct-aggregation-widget"
                  style={{
                    padding: "15px",
                    background: "#e6f7ff",
                    border: "1px solid #91caff",
                    borderRadius: "4px",
                    textAlign: "center",
                    marginBottom: "15px",
                  }}
                >
                  <div style={{ fontSize: "14px", color: "#666" }}>
                    {content.data.title || content.data.label || "Result"}
                  </div>
                  <div
                    style={{
                      fontSize: "24px",
                      fontWeight: "bold",
                      margin: "10px 0",
                    }}
                  >
                    {content.data.value ?? content.data.count ?? 0}
                  </div>
                  {content.data.subtitle && (
                    <div style={{ fontSize: "12px", color: "#999" }}>
                      {content.data.subtitle}
                    </div>
                  )}
                </div>
              ) : (
                /* All other widget types use the widget container */
                <WidgetContainer
                  widgetType={content.metadata?.widgetType || content.type}
                  widgetData={content}
                  onAction={handleWidgetAction}
                  onError={handleWidgetError}
                  namespace={namespace}
                  messageId={messageId}
                  showFallback={true}
                  widgetTransition={widgetTypeTransition}
                  metadata={content.metadata}
                />
              )}
            </div>
          )}
        </>
      ) : (
        <div className="text-content">{content}</div>
      )}
    </Message>
  );
};

AIMessage.propTypes = {
  content: PropTypes.oneOfType([PropTypes.string, PropTypes.object]).isRequired,
  timestamp: PropTypes.oneOfType([
    PropTypes.string,
    PropTypes.number,
    PropTypes.instanceOf(Date),
  ]),
  onWidgetAction: PropTypes.func,
  namespace: PropTypes.string,
  messageId: PropTypes.string,
};

AIMessage.defaultProps = {
  timestamp: null,
  onWidgetAction: null,
  namespace: null,
  messageId: null,
};

export default AIMessage;
