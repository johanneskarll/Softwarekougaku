PRAGMA foreign_keys = ON;

CREATE TABLE classes (
  class_id TEXT PRIMARY KEY,
  department TEXT NOT NULL,
  grade INTEGER NOT NULL CHECK (grade BETWEEN 1 AND 5)
);

CREATE TABLE students (
  student_id TEXT PRIMARY KEY,
  student_name TEXT NOT NULL,
  class_id TEXT NOT NULL,
  FOREIGN KEY (class_id) REFERENCES classes(class_id)
);

CREATE TABLE teachers (
  teacher_id TEXT PRIMARY KEY,
  teacher_name TEXT NOT NULL,
  email TEXT
);

CREATE TABLE user_accounts (
  account_id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','teacher')),
  student_id TEXT UNIQUE,
  teacher_id TEXT UNIQUE,
  CHECK (
    (role='student' AND student_id IS NOT NULL AND teacher_id IS NULL) OR
    (role='teacher' AND teacher_id IS NOT NULL AND student_id IS NULL)
  ),
  FOREIGN KEY (student_id) REFERENCES students(student_id),
  FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
);

CREATE TABLE courses (
  course_id TEXT PRIMARY KEY,
  course_name TEXT NOT NULL,
  teacher_id TEXT NOT NULL,
  grade INTEGER NOT NULL CHECK (grade BETWEEN 1 AND 5),
  term TEXT NOT NULL,
  FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
);

CREATE TABLE enrollments (
  enrollment_id TEXT PRIMARY KEY,
  student_id TEXT NOT NULL,
  course_id TEXT NOT NULL,
  enrolled_at TEXT,
  UNIQUE (student_id, course_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id),
  FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

CREATE TABLE groups (
  group_id TEXT PRIMARY KEY,
  group_name TEXT NOT NULL,
  course_id TEXT NOT NULL,
  FOREIGN KEY (course_id) REFERENCES courses(course_id)
);

CREATE TABLE group_memberships (
  membership_id TEXT PRIMARY KEY,
  group_id TEXT NOT NULL,
  student_id TEXT NOT NULL,
  joined_at TEXT,
  UNIQUE (group_id, student_id),
  FOREIGN KEY (group_id) REFERENCES groups(group_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id)
);

CREATE TABLE meetings (
  meeting_id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id TEXT NOT NULL,
  session_no INTEGER NOT NULL CHECK (session_no >= 1),
  meeting_title TEXT,
  started_at TEXT,
  ended_at TEXT,
  status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned','ongoing','finished')),
  UNIQUE (group_id, session_no),
  FOREIGN KEY (group_id) REFERENCES groups(group_id)
);

CREATE TABLE meeting_participants (
  meeting_id INTEGER NOT NULL,
  student_id TEXT NOT NULL,
  joined_at TEXT,
  left_at TEXT,
  PRIMARY KEY (meeting_id, student_id),
  FOREIGN KEY (meeting_id) REFERENCES meetings(meeting_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id)
);

CREATE TABLE recordings (
  recording_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  student_id TEXT NOT NULL,
  file_path TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  consent_status TEXT NOT NULL CHECK (consent_status IN ('同意','未同意','撤回')),
  FOREIGN KEY (meeting_id, student_id) REFERENCES meeting_participants(meeting_id, student_id)
);

CREATE TABLE shared_files (
  file_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  uploader_student_id TEXT NOT NULL,
  file_name TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  uploaded_at TEXT NOT NULL,
  FOREIGN KEY (meeting_id, uploader_student_id) REFERENCES meeting_participants(meeting_id, student_id)
);

CREATE TABLE utterance_memos (
  memo_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  speaker_student_id TEXT NOT NULL,
  memo_content TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY (meeting_id, speaker_student_id) REFERENCES meeting_participants(meeting_id, student_id)
);

CREATE TABLE activity_logs (
  log_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  student_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  occurred_at TEXT NOT NULL,
  duration_seconds INTEGER CHECK (duration_seconds IS NULL OR duration_seconds >= 0),
  details TEXT,
  FOREIGN KEY (meeting_id, student_id) REFERENCES meeting_participants(meeting_id, student_id)
);

CREATE TABLE peer_evaluations (
  evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  evaluator_student_id TEXT NOT NULL,
  evaluated_student_id TEXT NOT NULL,
  rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (meeting_id, evaluator_student_id, evaluated_student_id),
  CHECK (evaluator_student_id <> evaluated_student_id),
  FOREIGN KEY (meeting_id, evaluator_student_id) REFERENCES meeting_participants(meeting_id, student_id),
  FOREIGN KEY (meeting_id, evaluated_student_id) REFERENCES meeting_participants(meeting_id, student_id)
);

CREATE TABLE teacher_reports (
  report_id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL,
  reporter_student_id TEXT NOT NULL,
  teacher_id TEXT NOT NULL,
  report_content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT '未確認' CHECK (status IN ('未確認','確認済み','対応中','対応完了')),
  created_at TEXT NOT NULL,
  FOREIGN KEY (meeting_id, reporter_student_id) REFERENCES meeting_participants(meeting_id, student_id),
  FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
);

CREATE TABLE invitations (
  invitation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id TEXT NOT NULL,
  created_by_student_id TEXT NOT NULL,
  invite_code TEXT NOT NULL UNIQUE,
  expires_at TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  FOREIGN KEY (group_id) REFERENCES groups(group_id),
  FOREIGN KEY (created_by_student_id) REFERENCES students(student_id)
);

CREATE INDEX idx_meetings_group ON meetings(group_id);
CREATE INDEX idx_logs_meeting_time ON activity_logs(meeting_id, occurred_at);
CREATE INDEX idx_files_meeting ON shared_files(meeting_id);
CREATE INDEX idx_memos_meeting ON utterance_memos(meeting_id);