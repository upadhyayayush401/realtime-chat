-- Analysis queries for the chat database (work on MySQL 8+ and SQLite).

-- 1. Messages per room
SELECT r.name AS room, COUNT(m.id) AS messages
FROM rooms r
LEFT JOIN messages m ON m.room_id = r.id
GROUP BY r.id, r.name
ORDER BY messages DESC;

-- 2. Top chatters, with rank (window function)
SELECT u.username,
       COUNT(*) AS messages,
       RANK() OVER (ORDER BY COUNT(*) DESC) AS chatter_rank
FROM messages m
JOIN users u ON u.id = m.user_id
GROUP BY u.id, u.username
ORDER BY chatter_rank, u.username;

-- 3. Messages per day
SELECT DATE(created_at) AS day, COUNT(*) AS messages
FROM messages
GROUP BY DATE(created_at)
ORDER BY day;

-- 4. Users who registered but never posted
SELECT u.username
FROM users u
LEFT JOIN messages m ON m.user_id = u.id
WHERE m.id IS NULL
ORDER BY u.username;
