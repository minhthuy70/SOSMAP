-- Migration 016: Add incident attachments table
-- Version: 1.0.0
-- Description: Create dedicated table for incident attachments

CREATE TABLE IF NOT EXISTS incident_attachments (
  id SERIAL PRIMARY KEY,
  incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  file_name VARCHAR(255) NOT NULL,
  file_path VARCHAR(500) NOT NULL,
  file_type VARCHAR(50) NOT NULL,
  file_size INTEGER NOT NULL,
  mime_type VARCHAR(100),
  caption TEXT,
  is_primary BOOLEAN DEFAULT false,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_attachments_incident ON incident_attachments(incident_id);
CREATE INDEX IF NOT EXISTS idx_attachments_user ON incident_attachments(user_id);
CREATE INDEX IF NOT EXISTS idx_attachments_type ON incident_attachments(file_type);

-- Add trigger for updated_at
CREATE OR REPLACE FUNCTION update_attachments_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = CURRENT_TIMESTAMP;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_attachments_updated_at
  BEFORE UPDATE ON incident_attachments
  FOR EACH ROW
  EXECUTE FUNCTION update_attachments_updated_at();
