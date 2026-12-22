SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS vju_library CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE vju_library;
CREATE TABLE IF NOT EXISTS users (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 student_code VARCHAR(40) NOT NULL UNIQUE,
 full_name VARCHAR(160) NOT NULL,
 email VARCHAR(190) NULL,
 password_hash VARCHAR(255) NOT NULL,
 role ENUM('admin','student') NOT NULL DEFAULT 'student',
 active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS categories (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 name VARCHAR(120) NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS books (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 isbn VARCHAR(40) NULL,
 title VARCHAR(255) NOT NULL,
 author VARCHAR(180) NOT NULL,
 publisher VARCHAR(180) NULL,
 publish_year SMALLINT NULL,
 category_id BIGINT UNSIGNED NULL,
 description TEXT NULL,
 cover_url VARCHAR(500) NULL,
 location VARCHAR(120) NULL,
 total_copies INT UNSIGNED NOT NULL DEFAULT 1,
 available_copies INT UNSIGNED NOT NULL DEFAULT 1,
 ebook_url VARCHAR(500) NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_book_category FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE SET NULL,
 INDEX idx_book_title(title), INDEX idx_book_author(author)
);
CREATE TABLE IF NOT EXISTS loans (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT UNSIGNED NOT NULL,
 book_id BIGINT UNSIGNED NOT NULL,
 requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 borrowed_at DATETIME NULL,
 due_at DATETIME NULL,
 returned_at DATETIME NULL,
 status ENUM('pending','borrowed','returned','rejected') NOT NULL DEFAULT 'pending',
 admin_note VARCHAR(500) NULL,
 CONSTRAINT fk_loan_user FOREIGN KEY(user_id) REFERENCES users(id),
 CONSTRAINT fk_loan_book FOREIGN KEY(book_id) REFERENCES books(id),
 INDEX idx_loan_status_due(status,due_at), INDEX idx_loan_user(user_id)
);
CREATE TABLE IF NOT EXISTS training_programs (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 title VARCHAR(255) NOT NULL,
 academic_year VARCHAR(30) NULL,
 department VARCHAR(160) NULL,
 file_name VARCHAR(255) NOT NULL,
 file_path VARCHAR(500) NOT NULL,
 uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
INSERT IGNORE INTO categories(name) VALUES ('Công nghệ thông tin'),('Kinh tế'),('Ngoại ngữ'),('Khoa học xã hội'),('Văn học'),('Kỹ năng');
