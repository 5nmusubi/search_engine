//! Raft Consensus Algorithm Implementation
//!
//! A simplified implementation of the Raft distributed consensus algorithm
//! for leader election and log replication in distributed systems.
//!
//! # Architecture
//!
//! Raft divides consensus into three sub-problems:
//! - **Leader Election**: Exactly one leader is elected per term
//! - **Log Replication**: Leader replicates log entries to followers
//! - **Safety**: If a server has applied a log entry, no other server
//!   will apply a different entry for the same index
//!
//! # Quorum
//!
//! Raft requires a quorum (majority) of servers to agree on each decision.
//! For a cluster of N servers, quorum = (N/2) + 1.

use std::collections::HashMap;
use std::time::{Duration, Instant};

/// Node state in the Raft protocol
#[derive(Debug, Clone, PartialEq)]
pub enum NodeState {
    Follower,
    Candidate,
    Leader,
}

/// A single log entry in the replicated log
#[derive(Debug, Clone)]
pub struct LogEntry {
    pub term: u64,
    pub index: u64,
    pub command: Vec<u8>,
}

/// Configuration for a Raft node
#[derive(Debug, Clone)]
pub struct RaftConfig {
    pub node_id: u64,
    pub cluster_nodes: Vec<u64>,
    pub election_timeout_min: Duration,
    pub election_timeout_max: Duration,
    pub heartbeat_interval: Duration,
}

/// Main Raft node implementation
pub struct RaftNode {
    config: RaftConfig,
    state: NodeState,
    current_term: u64,
    voted_for: Option<u64>,
    log: Vec<LogEntry>,
    commit_index: u64,
    last_applied: u64,
    // Leader state
    next_index: HashMap<u64, u64>,
    match_index: HashMap<u64, u64>,
    // Timing
    last_heartbeat: Instant,
    election_deadline: Instant,
}

impl RaftNode {
    /// Create a new Raft node with the given configuration
    pub fn new(config: RaftConfig) -> Self {
        let now = Instant::now();
        RaftNode {
            state: NodeState::Follower,
            current_term: 0,
            voted_for: None,
            log: Vec::new(),
            commit_index: 0,
            last_applied: 0,
            next_index: HashMap::new(),
            match_index: HashMap::new(),
            last_heartbeat: now,
            election_deadline: now + config.election_timeout_min,
            config,
        }
    }

    /// Check if this node is the leader
    pub fn is_leader(&self) -> bool {
        self.state == NodeState::Leader
    }

    /// Start leader election
    pub fn start_election(&mut self) {
        self.current_term += 1;
        self.state = NodeState::Candidate;
        self.voted_for = Some(self.config.node_id);
        self.election_deadline = Instant::now() + self.config.election_timeout_max;
    }

    /// Handle a vote request from a candidate
    pub fn handle_vote_request(
        &mut self,
        candidate_id: u64,
        candidate_term: u64,
        last_log_index: u64,
        last_log_term: u64,
    ) -> (u64, bool) {
        // If candidate's term is less than ours, reject
        if candidate_term < self.current_term {
            return (self.current_term, false);
        }

        // If candidate's term is greater, update our term and become follower
        if candidate_term > self.current_term {
            self.current_term = candidate_term;
            self.state = NodeState::Follower;
            self.voted_for = None;
        }

        // Vote if we haven't voted for anyone else and candidate's log
        // is at least as up-to-date as ours
        let can_vote = self.voted_for.is_none()
            || self.voted_for == Some(candidate_id);
        let log_ok = self.is_log_up_to_date(last_log_index, last_log_term);

        if can_vote && log_ok {
            self.voted_for = Some(candidate_id);
            self.last_heartbeat = Instant::now();
            (self.current_term, true)
        } else {
            (self.current_term, false)
        }
    }

    /// Check if the candidate's log is at least as up-to-date as ours
    fn is_log_up_to_date(&self, last_index: u64, last_term: u64) -> bool {
        match self.log.last() {
            None => true,
            Some(entry) => {
                if last_term != entry.term {
                    last_term > entry.term
                } else {
                    last_index >= entry.index
                }
            }
        }
    }

    /// Append a new command (leader only)
    pub fn append_command(&mut self, command: Vec<u8>) -> Result<u64, &'static str> {
        if self.state != NodeState::Leader {
            return Err("Not the leader — cannot append commands");
        }

        let index = self.log.len() as u64 + 1;
        self.log.push(LogEntry {
            term: self.current_term,
            index,
            command,
        });

        Ok(index)
    }

    /// Get the number of nodes needed for quorum
    pub fn quorum_size(&self) -> usize {
        (self.config.cluster_nodes.len() / 2) + 1
    }

    /// Become the leader after winning an election
    pub fn become_leader(&mut self) {
        self.state = NodeState::Leader;
        let last_log = self.log.len() as u64 + 1;

        // Initialize leader state for all peers
        for &peer in &self.config.cluster_nodes {
            if peer != self.config.node_id {
                self.next_index.insert(peer, last_log);
                self.match_index.insert(peer, 0);
            }
        }
    }

    /// Apply committed entries to the state machine
    pub fn apply_committed(&mut self) -> Vec<Vec<u8>> {
        let mut applied = Vec::new();
        while self.last_applied < self.commit_index {
            self.last_applied += 1;
            if let Some(entry) = self.log.get(self.last_applied as usize - 1) {
                applied.push(entry.command.clone());
            }
        }
        applied
    }
}

fn main() {
    let config = RaftConfig {
        node_id: 1,
        cluster_nodes: vec![1, 2, 3, 4, 5],
        election_timeout_min: Duration::from_millis(150),
        election_timeout_max: Duration::from_millis(300),
        heartbeat_interval: Duration::from_millis(50),
    };

    let mut node = RaftNode::new(config);
    println!("Raft node created. Quorum size: {}", node.quorum_size());

    // Simulate leader election
    node.start_election();
    println!("Election started. Term: {}", node.current_term);

    node.become_leader();
    println!("Node became leader");

    // Append commands
    let idx = node.append_command(b"SET key1 value1".to_vec()).unwrap();
    println!("Command appended at index {}", idx);
}
